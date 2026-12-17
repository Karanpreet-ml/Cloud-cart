import math
import uuid
from datetime import datetime, timezone
from typing import Dict, Optional, List
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import or_, func

from app.db.session import get_db
from app.models.product import Product
from app.models.category import Category
from app.models.user import User
from app.schemas.product import (
    ImportedProductResponse,
    ImportedProductListResponse,
    ImportStatusUpdate,
    CategorizationResponse,
    ConfirmAddProductRequest,
    ScrapeUrlRequest,
    ScrapeUrlResponse,
    SaveScrapedItemsRequest,
)
from app.services.gemini_service import gemini_service
from app.scraper.playwright_fetcher import PlaywrightFetcher
from app.scraper.parser import MarketplaceParser
from app.scraper.pipeline import ImportPipeline
from app.scraper.validator import MarketplaceURLValidator, URLValidationError
from app.scraper import config as scraper_config
from app.routes.deps import get_current_admin_user, get_current_merchant_user

router = APIRouter(prefix="/imports", tags=["Product Imports"])


def _to_imported_response(
    p: Product,
    already_added: bool = False,
    seller_product_id: Optional[int] = None,
) -> ImportedProductResponse:
    cat_name = p.category.name if p.category else None
    cat_slug = p.category.slug if p.category else None

    # If unapproved, prefer AI-suggested category metadata if category wasn't explicitly set
    meta = p.source_metadata if isinstance(p.source_metadata, dict) else {}
    ai_cat = meta.get("ai_categorization", {})
    if not p.is_active and ai_cat.get("category_name") and (p.category is None or p.category.slug == "general-merchandise"):
        cat_name = ai_cat.get("category_name")
        cat_slug = ai_cat.get("category_slug") or cat_slug

    subcat = p.subcategory or ai_cat.get("subcategory")

    return ImportedProductResponse(
        id=p.id,
        name=p.name,
        slug=p.slug,
        description=p.description,
        price=p.price,
        original_price=p.original_price,
        brand=p.brand,
        badge=p.badge,
        stock=p.stock,
        image_url=p.image_url,
        category_id=p.category_id,
        category_name=cat_name,
        category_slug=cat_slug,
        subcategory=subcat,
        merchant_id=p.merchant_id,
        store_name=p.store_name,
        is_active=p.is_active,
        rating=p.rating,
        reviews_count=p.reviews_count,
        import_uuid=p.import_uuid,
        source_platform=p.source_platform,
        source_id=p.source_id,
        source_url=p.source_url,
        title_fingerprint=p.title_fingerprint,
        import_status=p.import_status or "ACTIVE",
        duplicate_of_id=p.duplicate_of_id,
        duplicate_score=p.duplicate_score,
        duplicate_reason=p.duplicate_reason,
        imported_at=p.imported_at,
        created_at=p.created_at,
        already_added=already_added,
        seller_product_id=seller_product_id,
    )


# ==============================================================================
# 🌐 URL-BASED PRODUCT SCRAPING ENDPOINT (ADMIN & SELLER EXCLUSIVE)
# ==============================================================================

@router.post(
    "/scrape",
    response_model=ScrapeUrlResponse,
    status_code=status.HTTP_200_OK,
    summary="Scrape products from Amazon or Flipkart URL (Admin and Seller exclusive)",
    description=(
        "Exclusively accessible to Administrators and Verified Sellers. "
        "Opens an Amazon or Flipkart product/search/category listing URL using Playwright Chromium, "
        "parses DOM product elements using BeautifulSoup, detects duplicates, "
        "and persists them into the database for review."
    ),
)
def scrape_products_from_url(
    payload: ScrapeUrlRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_merchant_user),
):
    """
    On-demand scraping endpoint for Amazon and Flipkart URLs.
    """
    target_url = payload.url.strip()
    try:
        clean_url, platform = MarketplaceURLValidator.validate_url(target_url)
    except URLValidationError as uve:
        logger.warning(f"URL validation failed for user #{current_user.id}: {uve}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Security / URL Validation Error: {str(uve)}",
        )

    # 1. Fetch HTML via Playwright
    fetcher = PlaywrightFetcher(headless=True)
    html, fetch_error = fetcher.fetch_page_html(clean_url)

    if fetch_error or not html:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Scraping halted: {fetch_error or 'Unable to fetch content from target URL'}",
        )

    # 2. Parse HTML via MarketplaceParser (Amazon / Flipkart)
    platform, items = MarketplaceParser.parse_listing(target_url, html)

    if not items or len(items) == 0:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No products could be extracted from this {platform} URL. Please verify the URL points to an active product or search listing page.",
        )

    # Clean / serialize items for JSON preview
    serialized_items = []
    for itm in items:
        clean = dict(itm)
        if "price" in clean and clean["price"] is not None:
            clean["price"] = float(clean["price"])
        if "original_price" in clean and clean["original_price"] is not None:
            clean["original_price"] = float(clean["original_price"])
        if "rating" in clean and clean["rating"] is not None:
            clean["rating"] = float(clean["rating"])
        serialized_items.append(clean)

    # If save_to_db is False (default for live preview on scraping page), return items without saving to DB
    if not payload.save_to_db:
        return ScrapeUrlResponse(
            batch_id=f"PREVIEW-{int(datetime.now(timezone.utc).timestamp())}",
            source_platform=platform,
            target_url=target_url,
            total_extracted=len(serialized_items),
            imported_count=0,
            flagged_count=0,
            skipped_count=0,
            failed_count=0,
            message=(
                f"Successfully extracted {len(serialized_items)} genuine products from {platform}! "
                f"Preview them below, then click 'Save All Items' to save them to the database."
            ),
            products=[],
            scraped_items=serialized_items,
        )

    # 3. Ingest into PostgreSQL with duplicate detection & AI category analysis
    is_admin = current_user.is_administrator or current_user.role == "ADMIN"
    merchant_id = None if is_admin else current_user.id
    store_name = (
        "CloudCart Curated Store"
        if is_admin
        else (current_user.store_name or current_user.name or f"Seller #{current_user.id}")
    )

    pipeline_result = ImportPipeline.run_pipeline(
        db=db,
        items=items,
        user_id=current_user.id,
        category_id=payload.category_id,
        merchant_id=merchant_id,
        store_name=store_name,
        source_platform=platform,
    )

    # Fetch recently imported / flagged records to return in response
    created_products: List[ImportedProductResponse] = []
    all_created = pipeline_result.get("imported_products", []) + pipeline_result.get("flagged_products", [])
    for p in all_created:
        try:
            created_products.append(_to_imported_response(p))
        except Exception:
            pass

    return ScrapeUrlResponse(
        batch_id=pipeline_result["batch_id"],
        source_platform=platform,
        target_url=target_url,
        total_extracted=pipeline_result["total"],
        imported_count=pipeline_result["imported"],
        flagged_count=pipeline_result["flagged"],
        skipped_count=pipeline_result["skipped"],
        failed_count=pipeline_result["failed"],
        message=(
            f"Successfully scraped {pipeline_result['total']} items from {platform}! "
            f"{pipeline_result['imported']} imported as new, "
            f"{pipeline_result['flagged']} flagged for duplicate review, "
            f"{pipeline_result['skipped']} skipped as exact duplicates."
        ),
        products=created_products,
        scraped_items=serialized_items,
    )


@router.post(
    "/save-scraped-items",
    response_model=ScrapeUrlResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Save previewed scraped products to database (strictly unpublished on live store)",
)
def save_scraped_items_to_db(
    payload: SaveScrapedItemsRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_merchant_user),
):
    """
    Saves a batch of previewed scraped items into PostgreSQL.
    Every item is stored with is_active = False (strictly hidden from the live customer storefront).
    Applies duplicate detection and dynamic AI category assignment.
    """
    if not payload.items or len(payload.items) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No scraped items provided to save.",
        )

    is_admin = current_user.is_administrator or current_user.role == "ADMIN"
    merchant_id = None if is_admin else current_user.id
    store_name = (
        "CloudCart Curated Store"
        if is_admin
        else (current_user.store_name or current_user.name or f"Seller #{current_user.id}")
    )
    platform = payload.source_platform or payload.items[0].get("source_platform", "AMAZON")

    use_live_ai = bool(payload.publish_live and len(payload.items) <= 15)
    pipeline_result = ImportPipeline.run_pipeline(
        db=db,
        items=payload.items,
        user_id=current_user.id,
        category_id=payload.category_id,
        merchant_id=merchant_id,
        store_name=store_name,
        source_platform=platform,
        use_live_ai=use_live_ai,
        publish_live=bool(payload.publish_live),
    )

    total_saved = pipeline_result["imported"] + pipeline_result["flagged"]
    if total_saved == 0 and pipeline_result["skipped"] == 0 and pipeline_result["failed"] > 0:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to save {pipeline_result['failed']} scraped items to the database.",
        )

    created_products: List[ImportedProductResponse] = []
    all_created = pipeline_result.get("imported_products", []) + pipeline_result.get("flagged_products", [])
    for p in all_created:
        try:
            created_products.append(_to_imported_response(p))
        except Exception:
            pass

    count = pipeline_result["imported"] + pipeline_result["flagged"]
    action_msg = (
        f"Published {count} product(s) live to the customer store!"
        if payload.publish_live
        else (
            f"Successfully saved {count} product(s) to database! "
            f"All items are kept private and unpublished from the live store until approved."
        )
    )

    return ScrapeUrlResponse(
        batch_id=pipeline_result["batch_id"],
        source_platform=platform,
        target_url="",
        total_extracted=pipeline_result["total"],
        imported_count=pipeline_result["imported"],
        flagged_count=pipeline_result["flagged"],
        skipped_count=pipeline_result["skipped"],
        failed_count=pipeline_result["failed"],
        message=action_msg,
        products=created_products,
        scraped_items=[],
    )


@router.post(
    "/admin/clear-unapproved",
    status_code=status.HTTP_200_OK,
    summary="Clear all unapproved imported products from database (Admin exclusive)",
)
def clear_unapproved_imported_products(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_admin_user),
):
    """
    Deletes all imported records that are unapproved and pending review.
    Does not affect live customer products.
    """
    deleted_count = (
        db.query(Product)
        .filter(
            Product.source_platform.isnot(None),
            Product.is_active == False,
            Product.import_status == "PENDING_REVIEW",
        )
        .delete(synchronize_session=False)
    )
    db.commit()
    return {
        "message": f"Successfully cleared {deleted_count} unapproved scraped products from database.",
        "deleted_count": deleted_count,
    }


# ==============================================================================
# 🛡️ ADMINISTRATOR GOVERNANCE ENDPOINTS
# ==============================================================================

@router.get(
    "/admin/products",
    response_model=ImportedProductListResponse,
    summary="List all imported products for Admin review",
)
def list_imported_products_admin(
    search: Optional[str] = Query(None, description="Search by title, brand, or ASIN/source_id"),
    category_id: Optional[int] = Query(None, description="Filter by category ID"),
    category_slug: Optional[str] = Query(None, description="Filter by category slug (e.g. mens-clothing, womens-clothing, clothing)"),
    subcategory: Optional[str] = Query(None, description="Filter by clothing/product subcategory (e.g. Pants & Trousers, Jackets, T-Shirts, Shirts)"),
    source_platform: Optional[str] = Query(None, description="Filter by source marketplace (e.g. AMAZON)"),
    import_status: Optional[str] = Query(None, description="Filter by import status (ACTIVE, FLAGGED_DUPLICATE, APPROVED, REJECTED)"),
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(12, ge=1, le=100, description="Page size"),
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    """
    Returns all imported products with rich marketplace metadata, duplicate warnings,
    and review statuses for administrator governance.
    """
    query = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(
            Product.source_platform.in_(["AMAZON", "FLIPKART"]),
            Product.source_id.isnot(None),
            Product.import_uuid.isnot(None),
        )
    )

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Product.name.ilike(term),
                Product.brand.ilike(term),
                Product.source_id.ilike(term),
                Product.description.ilike(term),
            )
        )

    if category_id:
        cat_obj = db.query(Category).filter(Category.id == category_id).first()
        if cat_obj and cat_obj.slug == "clothing":
            query = query.join(Product.category).filter(
                Category.slug.in_(["clothing", "mens-clothing", "womens-clothing"])
            )
        else:
            query = query.filter(Product.category_id == category_id)
    elif category_slug and category_slug.strip().lower() != "all":
        slug_l = category_slug.strip().lower()
        if slug_l == "clothing":
            query = query.join(Product.category).filter(
                Category.slug.in_(["clothing", "mens-clothing", "womens-clothing"])
            )
        else:
            query = query.join(Product.category).filter(Category.slug == slug_l)

    if subcategory and subcategory.strip() and subcategory.strip().upper() != "ALL":
        query = query.filter(Product.subcategory.ilike(subcategory.strip()))

    if source_platform and source_platform.upper() != "ALL":
        query = query.filter(Product.source_platform.ilike(source_platform.strip()))

    if import_status and import_status.upper() != "ALL":
        st = import_status.strip().upper()
        if st in ("ACTIVE", "PENDING_REVIEW", "PENDING"):
            query = query.filter(Product.import_status.in_(["ACTIVE", "PENDING_REVIEW", "PENDING"]))
        else:
            query = query.filter(Product.import_status == st)

    total = query.count()
    pages = math.ceil(total / size) if total > 0 else 1
    offset = (page - 1) * size

    products = (
        query.order_by(
            Product.imported_at.desc().nullslast(),
            Product.created_at.desc(),
            Product.id.desc(),
        )
        .offset(offset)
        .limit(size)
        .all()
    )

    items = [_to_imported_response(p) for p in products]

    return ImportedProductListResponse(
        items=items,
        total=total,
        page=page,
        size=size,
        pages=pages,
    )


@router.get(
    "/admin/stats",
    summary="Get import statistics and duplicate metrics",
)
def get_import_stats(
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    """
    Returns metrics on imported products for the Admin dashboard summary.
    """
    base = db.query(Product).filter(
        Product.source_platform.in_(["AMAZON", "FLIPKART"]),
        Product.source_id.isnot(None),
        Product.import_uuid.isnot(None),
    )

    total_imported = base.count()
    pending_review = base.filter(Product.import_status == "FLAGGED_DUPLICATE").count()
    approved = base.filter(Product.import_status == "APPROVED").count()
    rejected = base.filter(Product.import_status == "REJECTED").count()
    active = base.filter(Product.import_status.in_(["ACTIVE", "PENDING_REVIEW", "PENDING"])).count()

    # Marketplace counts
    platform_counts = (
        db.query(Product.source_platform, func.count(Product.id))
        .filter(Product.source_platform.isnot(None))
        .group_by(Product.source_platform)
        .all()
    )
    platforms = {p: cnt for p, cnt in platform_counts if p}

    return {
        "total_imported": total_imported,
        "pending_review": pending_review,
        "approved": approved,
        "rejected": rejected,
        "active": active,
        "platforms": platforms,
    }


@router.patch(
    "/admin/products/{product_id}/status",
    response_model=ImportedProductResponse,
    summary="Approve, reject, or update status of an imported product",
)
def update_imported_product_status(
    product_id: int,
    payload: ImportStatusUpdate,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    """
    Allows administrators to approve or reject imported records.
    - APPROVED: Automatically detects and assigns the appropriate existing category via Gemini AI (if not already set),
      sets import_status='APPROVED' and is_active=True.
    - REJECTED: Sets import_status='REJECTED' and is_active=False.
    """
    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id)
        .first()
    )

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID #{product_id} not found.",
        )

    product.import_status = payload.status
    if payload.status == "APPROVED":
        product.is_active = True
        # AI automatically analyzes product and assigns or creates suitable category
        try:
            category, ai_res = gemini_service.categorize_and_assign(
                db=db,
                title=product.name,
                description=product.description,
                image_url=product.image_url,
                brand=product.brand,
            )
            product.category_id = category.id
            product.subcategory = ai_res.subcategory
            meta = dict(product.source_metadata) if isinstance(product.source_metadata, dict) else {}
            meta["ai_categorization"] = ai_res.model_dump()
            product.source_metadata = meta
        except Exception as exc:
            logger.warning(f"Error during approval AI categorization: {exc}")
    elif payload.status in ("REJECTED", "ACTIVE", "PENDING_REVIEW", "FLAGGED_DUPLICATE"):
        product.is_active = False

    db.commit()
    db.refresh(product)
    return _to_imported_response(product)


@router.post(
    "/admin/products/{product_id}/approve",
    response_model=ImportedProductResponse,
    summary="Approve imported product and auto-detect category with AI",
)
def approve_and_categorize_admin(
    product_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    """
    Admin one-click approval:
    Automatically uses Gemini AI to detect the appropriate category from product name & details
    (creating a suitable new category if one does not exist), assigns it, and approves to live store.
    """
    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id)
        .first()
    )

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID #{product_id} not found.",
        )

    # Analyze with AI and assign or create category
    category, ai_res = gemini_service.categorize_and_assign(
        db=db,
        title=product.name,
        description=product.description,
        image_url=product.image_url,
        brand=product.brand,
    )
    product.category_id = category.id
    product.subcategory = ai_res.subcategory
    meta = dict(product.source_metadata) if isinstance(product.source_metadata, dict) else {}
    meta["ai_categorization"] = ai_res.model_dump()
    product.source_metadata = meta
    product.import_status = "APPROVED"
    product.is_active = True

    db.commit()
    db.refresh(product)
    return _to_imported_response(product)


@router.post(
    "/admin/recategorize-clothing",
    summary="Deep AI re-categorization of clothing products into Men's/Women's Clothing and subcategories",
)
def recategorize_clothing_imports(
    use_live_ai: bool = Query(False, description="When true, uses Gemini Vision on ambiguous unisex items"),
    db: Session = Depends(get_db),
    _: User = Depends(get_current_admin_user),
):
    """
    Analyzes all apparel products in the catalog and organizes them cleanly into:
    - Department: Men's Clothing / Women's Clothing / Clothing
    - Subcategory: Pants & Trousers, Jackets, T-Shirts, Shirts, Hoodies & Sweatshirts, Dresses & Kurtis
    """
    all_prods = db.query(Product).options(joinedload(Product.category)).all()
    categories_cache = db.query(Category).filter(Category.is_active == True).all()
    updated_count = 0
    breakdown: Dict[str, int] = {}

    for p in all_prods:
        cat_slug = (p.category.slug if p.category else "").lower()
        hierarchy = gemini_service.classify_clothing_hierarchy(p.name, p.description)
        if not hierarchy and cat_slug not in ("clothing", "mens-clothing", "womens-clothing"):
            continue

        # Run Gemini Vision on ambiguous unisex items when requested, or deterministic hierarchy otherwise
        is_ambiguous = hierarchy is not None and hierarchy[0] == "clothing"
        cat, ai_res = gemini_service.categorize_and_assign(
            db=db,
            title=p.name,
            description=p.description,
            create_new_category=True,
            use_live_ai=(use_live_ai and is_ambiguous),
            categories_cache=categories_cache if not (use_live_ai and is_ambiguous) else None,
            image_url=p.image_url,
            brand=p.brand,
        )
        new_subcat = ai_res.subcategory or (hierarchy[2] if hierarchy else p.subcategory)
        changed = (p.category_id != cat.id) or (p.subcategory != new_subcat)
        if changed:
            p.category_id = cat.id
            p.subcategory = new_subcat
            meta = dict(p.source_metadata) if isinstance(p.source_metadata, dict) else {}
            meta["ai_categorization"] = ai_res.model_dump()
            p.source_metadata = meta
            updated_count += 1

        bucket_key = f"{cat.name} -> {new_subcat or 'General'}"
        breakdown[bucket_key] = breakdown.get(bucket_key, 0) + 1

    db.commit()
    return {
        "updated_count": updated_count,
        "breakdown": breakdown,
        "message": f"Categorized {updated_count} apparel items into Men's/Women's Clothing and subcategories.",
    }


@router.delete(
    "/admin/products/{product_id}",
    summary="Permanently delete an imported product record",
)
def delete_imported_product(
    product_id: int,
    db: Session = Depends(get_db),
    current_admin: User = Depends(get_current_admin_user),
):
    """
    Permanently removes an imported product record from the master catalog.
    """
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product with ID #{product_id} not found.",
        )

    product_name = product.name
    db.delete(product)
    db.commit()

    return {
        "message": f"Imported product '{product_name}' (ID #{product_id}) was successfully deleted.",
        "id": product_id,
    }


# ==============================================================================
# 🏪 SELLER / MERCHANT SELF-SERVICE IMPORT ENDPOINTS
# ==============================================================================

@router.get(
    "/merchant/products",
    response_model=ImportedProductListResponse,
    summary="List eligible imported products for seller catalog onboarding",
)
def list_imported_products_merchant(
    search: Optional[str] = Query(None, description="Search by title, brand, or ASIN"),
    category_id: Optional[int] = Query(None, description="Filter by category ID"),
    category_slug: Optional[str] = Query(None, description="Filter by category slug"),
    subcategory: Optional[str] = Query(None, description="Filter by clothing/product subcategory"),
    source_platform: Optional[str] = Query(None, description="Filter by source marketplace (e.g. AMAZON)"),
    page: int = Query(1, ge=1, description="Page number"),
    size: int = Query(12, ge=1, le=100, description="Page size"),
    db: Session = Depends(get_db),
    current_merchant: User = Depends(get_current_merchant_user),
):
    """
    Returns eligible imported products available for sellers to add to their personal store catalog.
    Excludes REJECTED items.
    Dynamically indicates whether each item has already been added to the current seller's catalogue.
    """
    # Eligible master imported items (master pool: merchant_id is null or master record)
    query = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(
            Product.source_platform.in_(["AMAZON", "FLIPKART"]),
            Product.source_id.isnot(None),
            Product.import_uuid.isnot(None),
            or_(
                Product.import_status != "REJECTED",
                Product.import_status.is_(None),
            ),
            # Only master templates or pool items (not products already cloned by other sellers)
            or_(
                Product.merchant_id.is_(None),
                Product.merchant_id == current_merchant.id,
                Product.import_status != "SELLER_CATALOG",
            ),
            Product.import_status != "SELLER_CATALOG",  # exclude child clones from search pool
        )
    )

    if search and search.strip():
        term = f"%{search.strip()}%"
        query = query.filter(
            or_(
                Product.name.ilike(term),
                Product.brand.ilike(term),
                Product.source_id.ilike(term),
                Product.description.ilike(term),
            )
        )

    if category_id:
        cat_obj = db.query(Category).filter(Category.id == category_id).first()
        if cat_obj and cat_obj.slug == "clothing":
            query = query.join(Product.category).filter(
                Category.slug.in_(["clothing", "mens-clothing", "womens-clothing"])
            )
        else:
            query = query.filter(Product.category_id == category_id)
    elif category_slug and category_slug.strip().lower() != "all":
        slug_l = category_slug.strip().lower()
        if slug_l == "clothing":
            query = query.join(Product.category).filter(
                Category.slug.in_(["clothing", "mens-clothing", "womens-clothing"])
            )
        else:
            query = query.join(Product.category).filter(Category.slug == slug_l)

    if subcategory and subcategory.strip() and subcategory.strip().upper() != "ALL":
        query = query.filter(Product.subcategory.ilike(subcategory.strip()))

    if source_platform and source_platform.upper() != "ALL":
        query = query.filter(Product.source_platform.ilike(source_platform.strip()))

    total = query.count()
    pages = math.ceil(total / size) if total > 0 else 1
    offset = (page - 1) * size

    products = (
        query.order_by(
            Product.imported_at.desc().nullslast(),
            Product.created_at.desc(),
            Product.id.desc(),
        )
        .offset(offset)
        .limit(size)
        .all()
    )

    # Find which source_ids or products are already added by this merchant
    existing_seller_prods = (
        db.query(Product.id, Product.source_id)
        .filter(
            Product.merchant_id == current_merchant.id,
            Product.source_id.isnot(None),
        )
        .all()
    )
    existing_source_map = {row.source_id: row.id for row in existing_seller_prods if row.source_id}

    items = []
    for p in products:
        already_added = False
        seller_prod_id = None
        if p.merchant_id == current_merchant.id:
            already_added = True
            seller_prod_id = p.id
        elif p.source_id and p.source_id in existing_source_map:
            already_added = True
            seller_prod_id = existing_source_map[p.source_id]

        items.append(_to_imported_response(p, already_added=already_added, seller_product_id=seller_prod_id))

    return ImportedProductListResponse(
        items=items,
        total=total,
        page=page,
        size=size,
        pages=pages,
    )


@router.post(
    "/merchant/add-product/{product_id}",
    response_model=ImportedProductResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Add an imported product into seller's personal store catalogue",
)
def add_imported_product_to_seller(
    product_id: int,
    db: Session = Depends(get_db),
    current_merchant: User = Depends(get_current_merchant_user),
):
    """
    Onboards an imported product into the seller's personal store catalogue:
    - Maintains separate seller product ownership (merchant_id = current_merchant.id).
    - Prevents repeated additions of the same product.
    - Sets initial store inventory stock.
    - Keeps full traceability to original marketplace source.
    """
    master_product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id)
        .first()
    )

    if not master_product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Imported product with ID #{product_id} was not found.",
        )

    if master_product.import_status == "REJECTED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This product has been rejected by platform administrators and cannot be added.",
        )

    # Check if seller has already added this product (prevent repeated additions)
    existing = None
    if master_product.source_id:
        existing = (
            db.query(Product)
            .filter(
                Product.merchant_id == current_merchant.id,
                Product.source_id == master_product.source_id,
            )
            .first()
        )
    elif master_product.merchant_id == current_merchant.id:
        existing = master_product

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Product '{master_product.name}' is already in your catalogue (Item #{existing.id}). Repeated additions are not permitted.",
        )

    # Generate unique slug for seller
    raw_slug = master_product.slug[:160]
    unique_suffix = f"s{current_merchant.id}-{uuid.uuid4().hex[:6]}"
    seller_slug = f"{raw_slug}-{unique_suffix}"

    seller_store_name = (
        current_merchant.store_name
        or current_merchant.name
        or f"Seller #{current_merchant.id}"
    )

    # Ensure category exists in store when seller adds the product
    seller_cat_id = master_product.category_id
    meta = master_product.source_metadata if isinstance(master_product.source_metadata, dict) else {}
    ai_cat = meta.get("ai_categorization", {})
    if ai_cat.get("is_new_category") and ai_cat.get("category_name"):
        new_cat = gemini_service.ensure_category_exists_or_create(
            db=db,
            cat_name=ai_cat["category_name"],
            cat_slug=ai_cat.get("category_slug"),
            cat_desc=ai_cat.get("new_category_description"),
        )
        seller_cat_id = new_cat.id
        master_product.category_id = new_cat.id
        db.flush()

    seller_product = Product(
        name=master_product.name,
        slug=seller_slug,
        description=master_product.description,
        price=master_product.price,
        original_price=master_product.original_price,
        brand=master_product.brand,
        badge=master_product.badge,
        stock=15,  # Starting seller inventory stock
        image_url=master_product.image_url,
        category_id=seller_cat_id,
        merchant_id=current_merchant.id,  # STRICT SELLER OWNERSHIP
        store_name=seller_store_name,
        is_active=True,
        is_featured=False,
        rating=master_product.rating or 4.5,
        reviews_count=0,
        # Tracing & metadata
        import_uuid=str(uuid.uuid4()),
        source_platform=master_product.source_platform or "AMAZON",
        source_id=master_product.source_id,
        source_url=master_product.source_url,
        source_metadata=master_product.source_metadata,
        import_status="SELLER_CATALOG",
        imported_at=datetime.now(timezone.utc),
    )

    try:
        db.add(seller_product)
        db.commit()
        db.refresh(seller_product)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to onboard product into your catalogue: {exc}",
        )

    return _to_imported_response(
        seller_product,
        already_added=True,
        seller_product_id=seller_product.id,
    )


# ==============================================================================
# 🤖 GEMINI AI CATEGORIZATION & WORKFLOW (PROMPT 4)
# ==============================================================================

@router.post(
    "/categorize/{product_id}",
    response_model=CategorizationResponse,
    summary="Get Gemini AI category recommendation for an imported product",
)
def categorize_imported_product(
    product_id: int,
    force_recategorize: bool = Query(False, description="Whether to bypass cache and re-query Gemini"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_merchant_user),
):
    """
    Workflow Step 1-6 (Prompt 4):
    Initiated ONLY when user clicks 'Add Product'.
    Retrieves stored product title and description, queries Gemini with existing database categories,
    and returns structured category proposal for frontend confirmation.
    Caches result to avoid unnecessary API consumption unless force_recategorize=True.
    """
    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id)
        .first()
    )

    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Imported product #{product_id} not found.",
        )

    # Fetch active database categories
    categories = db.query(Category).filter(Category.is_active == True).order_by(Category.name.asc()).all()
    available_cats = [{"id": c.id, "name": c.name, "slug": c.slug, "description": c.description} for c in categories]

    # Check for cached categorization (unless explicitly requesting recategorization)
    metadata = product.source_metadata if isinstance(product.source_metadata, dict) else {}
    cached_ai = metadata.get("ai_categorization") if isinstance(metadata, dict) else None

    if cached_ai and not force_recategorize and cached_ai.get("status"):
        return CategorizationResponse(
            product_id=product.id,
            product_name=product.name,
            current_category_id=product.category_id,
            current_category_name=product.category.name if product.category else None,
            suggested_category_id=cached_ai.get("category_id"),
            suggested_category_name=cached_ai.get("category_name"),
            suggested_category_slug=cached_ai.get("category_slug"),
            subcategory=cached_ai.get("subcategory"),
            confidence=float(cached_ai.get("confidence", 0.0)),
            status=cached_ai.get("status", "Needs Manual Review"),
            reason=cached_ai.get("reason", "Retrieved from cached AI categorization."),
            is_cached=True,
            available_categories=available_cats,
        )

    # Call Gemini AI with dynamic category creation support
    category, ai_result = gemini_service.categorize_and_assign(
        db=db,
        title=product.name,
        description=product.description,
        image_url=product.image_url,
        brand=product.brand,
    )

    # Refresh categories to include any newly created category
    categories = db.query(Category).filter(Category.is_active == True).order_by(Category.name.asc()).all()
    available_cats = [{"id": c.id, "name": c.name, "slug": c.slug, "description": c.description} for c in categories]

    # Cache AI result in source_metadata
    try:
        new_meta = dict(metadata) if isinstance(metadata, dict) else {}
        new_meta["ai_categorization"] = ai_result.model_dump()
        product.source_metadata = new_meta
        product.category_id = category.id
        db.commit()
    except Exception as exc:
        db.rollback()

    return CategorizationResponse(
        product_id=product.id,
        product_name=product.name,
        current_category_id=product.category_id,
        current_category_name=product.category.name if product.category else None,
        suggested_category_id=category.id,
        suggested_category_name=category.name,
        suggested_category_slug=category.slug,
        subcategory=ai_result.subcategory,
        confidence=ai_result.confidence,
        status=ai_result.status,
        reason=ai_result.reason,
        is_new_category=ai_result.is_new_category,
        is_cached=False,
        available_categories=available_cats,
    )


@router.post(
    "/confirm-add/{product_id}",
    response_model=ImportedProductResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Confirm category and onboard product into catalogue",
)
def confirm_and_add_product(
    product_id: int,
    payload: ConfirmAddProductRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_merchant_user),
):
    """
    Workflow Step 8-9 (Prompt 4):
    User confirms or selects another category. After confirmation, creates the product
    in the existing Cloudcart catalogue with separate ownership and non-duplication.
    """
    master_product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id)
        .first()
    )

    if not master_product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Imported product with ID #{product_id} was not found.",
        )

    # Verify category exists in database or create dynamically upon approval
    target_category = None
    if payload.category_id:
        target_category = db.query(Category).filter(Category.id == payload.category_id).first()
    if not target_category and payload.category_name:
        target_category = gemini_service.ensure_category_exists_or_create(
            db=db,
            cat_name=payload.category_name,
        )
    if not target_category:
        meta = master_product.source_metadata if isinstance(master_product.source_metadata, dict) else {}
        ai_cat = meta.get("ai_categorization", {})
        if ai_cat.get("category_name"):
            target_category = gemini_service.ensure_category_exists_or_create(
                db=db,
                cat_name=ai_cat["category_name"],
                cat_slug=ai_cat.get("category_slug"),
                cat_desc=ai_cat.get("new_category_description"),
            )
        else:
            target_category = master_product.category or db.query(Category).filter(Category.slug == "general-merchandise").first()

    if not target_category:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Valid category could not be resolved or confirmed.",
        )

    # Check if seller has already added this product (prevent repeated additions)
    existing = None
    if master_product.source_id:
        existing = (
            db.query(Product)
            .filter(
                Product.merchant_id == current_user.id,
                Product.source_id == master_product.source_id,
            )
            .first()
        )
    elif master_product.merchant_id == current_user.id:
        existing = master_product

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Product '{master_product.name}' is already in your catalogue (Item #{existing.id}). Repeated additions are not permitted.",
        )

    # Generate unique slug for seller
    raw_slug = master_product.slug[:160]
    unique_suffix = f"s{current_user.id}-{uuid.uuid4().hex[:6]}"
    seller_slug = f"{raw_slug}-{unique_suffix}"

    seller_store_name = (
        current_user.store_name
        or current_user.name
        or f"Seller #{current_user.id}"
    )

    # Update metadata with confirmed category
    meta = dict(master_product.source_metadata) if isinstance(master_product.source_metadata, dict) else {}
    meta["confirmed_category"] = {
        "category_id": target_category.id,
        "category_name": target_category.name,
        "subcategory": payload.subcategory,
        "confirmed_by_user_id": current_user.id,
        "confirmed_at": datetime.now(timezone.utc).isoformat(),
    }

    seller_product = Product(
        name=master_product.name,
        slug=seller_slug,
        description=master_product.description,
        price=payload.price or master_product.price,
        original_price=master_product.original_price,
        brand=master_product.brand,
        badge=payload.subcategory or master_product.badge,
        stock=payload.stock if payload.stock is not None else 15,
        image_url=master_product.image_url,
        category_id=target_category.id,  # CONFIRMED CATEGORY SAVED IN DB
        subcategory=payload.subcategory or master_product.subcategory,
        merchant_id=current_user.id,     # STRICT SELLER OWNERSHIP
        store_name=seller_store_name,
        is_active=True,
        is_featured=False,
        rating=master_product.rating or 4.5,
        reviews_count=0,
        import_uuid=str(uuid.uuid4()),
        source_platform=master_product.source_platform or "AMAZON",
        source_id=master_product.source_id,
        source_url=master_product.source_url,
        source_metadata=meta,
        import_status="SELLER_CATALOG",
        imported_at=datetime.now(timezone.utc),
    )

    try:
        db.add(seller_product)
        db.commit()
        db.refresh(seller_product)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to onboard product with confirmed category: {exc}",
        )

    return _to_imported_response(
        seller_product,
        already_added=True,
        seller_product_id=seller_product.id,
    )


@router.post(
    "/merchant/auto-add/{product_id}",
    response_model=ImportedProductResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Auto-detect category with AI and add product directly to seller catalogue",
)
def auto_add_product_merchant(
    product_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_merchant_user),
):
    """
    Automatic Seller Workflow:
    Uses Gemini AI to detect the product's appropriate category using its name and keywords,
    assigns it to the matching existing database category, and adds it directly to the seller's store.
    """
    master_product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id)
        .first()
    )

    if not master_product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Imported product with ID #{product_id} was not found.",
        )

    if master_product.import_status == "REJECTED":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This product has been rejected by platform administrators and cannot be added.",
        )

    # Check if seller has already added this product
    existing = None
    if master_product.source_id:
        existing = (
            db.query(Product)
            .filter(
                Product.merchant_id == current_user.id,
                Product.source_id == master_product.source_id,
            )
            .first()
        )
    elif master_product.merchant_id == current_user.id:
        existing = master_product

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Product '{master_product.name}' is already in your catalogue (Item #{existing.id}).",
        )

    # 1. Detect Category with Gemini AI (assign existing or create suitable new category)
    target_category, ai_res = gemini_service.categorize_and_assign(
        db=db,
        title=master_product.name,
        description=master_product.description,
        image_url=master_product.image_url,
        brand=master_product.brand,
    )
    target_category_id = target_category.id

    # Generate unique slug for seller
    raw_slug = master_product.slug[:160]
    unique_suffix = f"s{current_user.id}-{uuid.uuid4().hex[:6]}"
    seller_slug = f"{raw_slug}-{unique_suffix}"

    seller_store_name = (
        current_user.store_name
        or current_user.name
        or f"Seller #{current_user.id}"
    )

    meta = dict(master_product.source_metadata) if isinstance(master_product.source_metadata, dict) else {}
    meta["ai_categorization"] = ai_res.model_dump()
    meta["confirmed_category"] = {
        "category_id": target_category.id if target_category else target_category_id,
        "category_name": target_category.name if target_category else "Assigned Category",
        "subcategory": ai_res.subcategory,
        "auto_detected": True,
        "confirmed_by_user_id": current_user.id,
        "confirmed_at": datetime.now(timezone.utc).isoformat(),
    }

    seller_product = Product(
        name=master_product.name,
        slug=seller_slug,
        description=master_product.description,
        price=master_product.price,
        original_price=master_product.original_price,
        brand=master_product.brand,
        badge=ai_res.subcategory or master_product.badge,
        stock=15,
        image_url=master_product.image_url,
        category_id=target_category.id if target_category else target_category_id,
        subcategory=ai_res.subcategory or master_product.subcategory,
        merchant_id=current_user.id,
        store_name=seller_store_name,
        is_active=True,
        is_featured=False,
        rating=master_product.rating or 4.5,
        reviews_count=0,
        import_uuid=str(uuid.uuid4()),
        source_platform=master_product.source_platform or "AMAZON",
        source_id=master_product.source_id,
        source_url=master_product.source_url,
        source_metadata=meta,
        import_status="SELLER_CATALOG",
        imported_at=datetime.now(timezone.utc),
    )

    try:
        db.add(seller_product)
        db.commit()
        db.refresh(seller_product)
    except Exception as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to onboard product with AI category: {exc}",
        )

    return _to_imported_response(
        seller_product,
        already_added=True,
        seller_product_id=seller_product.id,
    )
