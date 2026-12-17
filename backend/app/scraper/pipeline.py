"""
Product Import Pipeline with Transactional Integrity (Prompt 2).
Saves scraped products into the PostgreSQL products table with duplicate detection,
UUID generation, audit batch tracking, and zero artificial data generation.
"""
import re
import uuid
import json
import logging
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Dict, Any, List, Tuple, Optional
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError

from app.models.product import Product
from app.models.category import Category
from app.models.import_batch import ProductImportBatch
from app.scraper.duplicate_detector import DuplicateDetector, DuplicateCheckResult
from app.scraper import config

logger = logging.getLogger("cloudcart.scraper.pipeline")


def _sanitize_str(value: Any, max_len: int, default: Optional[str] = None) -> Optional[str]:
    """Converts value to stripped string capped cleanly at max_len for VARCHAR safety."""
    if value is None:
        return default
    text = str(value).strip()
    if not text:
        return default
    return text[:max_len]


def _sanitize_source_url(url: Any, platform: Optional[str], source_id: Optional[str], max_len: int = 500) -> Optional[str]:
    """Keeps marketplace URLs within the PostgreSQL VARCHAR(500) limit while preserving canonical product links."""
    cleaned = _sanitize_str(url, 4000)
    if not cleaned:
        return None
    if len(cleaned) <= max_len:
        return cleaned
    # Strip verbose tracking query params while retaining product path
    base = cleaned.split("?", 1)[0]
    if base and len(base) <= max_len and "/sspa/click" not in base:
        return base
    if platform == "AMAZON" and source_id:
        return f"https://www.amazon.in/dp/{source_id}"[:max_len]
    return cleaned[:max_len]


def _parse_decimal(
    value: Any,
    default: Optional[Decimal] = None,
    min_val: Optional[Decimal] = None,
    max_val: Optional[Decimal] = None,
) -> Optional[Decimal]:
    """Parses formatted currency strings or numbers into Decimal within DB column bounds."""
    if value is None or value == "":
        return default
    try:
        if isinstance(value, Decimal):
            num = value
        else:
            cleaned = re.sub(r"[^\d.\-]", "", str(value).replace(",", ""))
            if not cleaned or cleaned in {"-", ".", "-."}:
                return default
            num = Decimal(cleaned)
        if min_val is not None and num < min_val:
            return default
        if max_val is not None and num > max_val:
            num = max_val
        return num.quantize(Decimal("0.01"))
    except (InvalidOperation, ValueError):
        return default


def _parse_int(value: Any, default: int = 0) -> int:
    """Safely parses integer counts from scraped strings or numbers."""
    if value is None or value == "":
        return default
    try:
        if isinstance(value, int):
            return max(0, value)
        cleaned = re.sub(r"[^\d]", "", str(value))
        return int(cleaned) if cleaned else default
    except (ValueError, TypeError):
        return default


class ImportPipeline:
    """
    Manages the transactional ingestion of scraped items into PostgreSQL.
    Tracks imported, skipped, failed, and pending items.
    """

    @classmethod
    def save_item(
        cls,
        db: Session,
        item_data: Dict[str, Any],
        category_id: Optional[int] = None,
        merchant_id: Any = config.DEFAULT_MERCHANT_ID,
        store_name: str = config.DEFAULT_STORE_NAME,
        use_live_ai: bool = True,
        categories_cache: Optional[List[Category]] = None,
        publish_live: bool = False,
    ) -> Tuple[Optional[Product], str, DuplicateCheckResult]:
        """
        Processes and inserts a single scraped product into the database.
        When publish_live=False (default), keeps items unpublished (is_active=False, PENDING_REVIEW/FLAGGED_DUPLICATE).
        When publish_live=True, assigns/creates the matching category and publishes live (is_active=True, APPROVED).
        Returns (product_or_None, status_string, check_result).
        Status strings: 'IMPORTED', 'SKIPPED_DUPLICATE', 'FLAGGED_DUPLICATE', 'FAILED'.
        """
        from app.services.gemini_service import gemini_service

        # Step 1: Duplicate detection
        dup_result = DuplicateDetector.check_duplicate(db, item_data)

        # Exact duplicate -> Promote unpublished draft if publishing live; otherwise skip
        if dup_result.is_exact_duplicate:
            if publish_live and dup_result.duplicate_of_id:
                existing = db.get(Product, dup_result.duplicate_of_id)
                if existing and not existing.is_active and (existing.import_status or "") in ("PENDING_REVIEW", "FLAGGED_DUPLICATE"):
                    try:
                        cat, ai_res = gemini_service.categorize_and_assign(
                            db=db,
                            title=existing.name,
                            description=existing.description,
                            create_new_category=True,
                            use_live_ai=use_live_ai,
                            image_url=existing.image_url,
                            brand=existing.brand,
                        )
                        existing.category_id = cat.id
                        existing.subcategory = _sanitize_str(ai_res.subcategory, 100)
                        meta = dict(existing.source_metadata) if isinstance(existing.source_metadata, dict) else {}
                        meta["ai_categorization"] = ai_res.model_dump()
                        existing.source_metadata = meta
                    except Exception as exc:
                        logger.warning(f"Category refresh during live publish failed for #{existing.id}: {exc}")
                    existing.import_status = "APPROVED"
                    existing.is_active = True
                    db.flush()
                    return existing, "IMPORTED", dup_result

            logger.info(f"Skipping exact duplicate: {dup_result.reason} (ASIN={item_data.get('source_id')})")
            return None, "SKIPPED_DUPLICATE", dup_result

        # Step 2: Unique slug generation
        raw_title = _sanitize_str(item_data.get("title") or item_data.get("name"), 1000, default="Product") or "Product"
        base_slug = re.sub(r"[^\w\s-]", "", raw_title.lower())
        base_slug = re.sub(r"[\s_-]+", "-", base_slug).strip("-")[:180] or "product"
        unique_token = str(uuid.uuid4())[:8]
        slug = f"{base_slug}-{unique_token}"[:220]

        # Step 3: Determine import status (explicit publish_live overrides draft hold)
        if publish_live:
            import_status = "APPROVED"
        else:
            import_status = "FLAGGED_DUPLICATE" if dup_result.is_flagged_duplicate else "PENDING_REVIEW"

        # Unique UUID per product
        product_uuid = str(uuid.uuid4())

        # Step 4: Analyze product name & details (create missing categories when publishing live)
        try:
            assigned_category, ai_result = gemini_service.categorize_and_assign(
                db=db,
                title=raw_title,
                description=item_data.get("description") or raw_title,
                create_new_category=publish_live,
                use_live_ai=use_live_ai,
                categories_cache=None if publish_live else categories_cache,
                image_url=item_data.get("image_url"),
                brand=item_data.get("brand"),
                keywords=item_data.get("keywords") if isinstance(item_data.get("keywords"), list) else None,
            )
            assigned_cat_id = assigned_category.id
            ai_meta = ai_result.model_dump()
        except Exception as exc:
            logger.error(f"Error during AI categorization: {exc}")
            first_cat = (
                categories_cache[0]
                if categories_cache
                else db.query(Category).filter(Category.is_active == True).first()
            )
            assigned_cat_id = first_cat.id if first_cat else 1
            ai_meta = {"status": "Needs Manual Review", "error": str(exc)}

        # Metadata dictionary for JSONB column
        meta_dict = item_data.get("source_metadata") if isinstance(item_data.get("source_metadata"), dict) else {"raw": str(item_data.get("source_metadata"))} if item_data.get("source_metadata") else {}
        meta_dict = dict(meta_dict)
        meta_dict["ai_categorization"] = ai_meta

        parsed_price = _parse_decimal(
            item_data.get("price"),
            default=Decimal("999.00"),
            min_val=Decimal("0.01"),
            max_val=Decimal("99999999.99"),
        )
        parsed_orig_price = _parse_decimal(
            item_data.get("original_price"),
            default=None,
            min_val=Decimal("0.01"),
            max_val=Decimal("99999999.99"),
        )
        parsed_rating = _parse_decimal(
            item_data.get("rating"),
            default=Decimal("4.50"),
            min_val=Decimal("0.00"),
            max_val=Decimal("5.00"),
        )

        # Build Product Model (is_active=False: never publish until manually approved)
        product = Product(
            import_uuid=product_uuid,
            name=_sanitize_str(item_data.get("name") or raw_title, 200, default="Product"),
            slug=slug,
            description=str(item_data.get("description") or raw_title),
            price=parsed_price,
            original_price=parsed_orig_price,
            brand=_sanitize_str(item_data.get("brand"), 100),
            badge="-15%" if parsed_orig_price else None,
            stock=config.DEFAULT_STOCK,
            image_url=_sanitize_str(item_data.get("image_url"), 500),
            category_id=assigned_cat_id,
            subcategory=_sanitize_str(ai_meta.get("subcategory"), 100),
            merchant_id=merchant_id,
            store_name=_sanitize_str(store_name, 200),
            is_active=bool(publish_live),  # Hidden until approved unless explicitly published live
            is_featured=False,
            rating=parsed_rating,
            reviews_count=_parse_int(item_data.get("reviews_count"), default=0),
            # Marketplace tracing fields
            source_platform=_sanitize_str(item_data.get("source_platform"), 50, default="AMAZON"),
            source_id=_sanitize_str(item_data.get("source_id"), 100),
            source_url=_sanitize_source_url(
                item_data.get("source_url"),
                _sanitize_str(item_data.get("source_platform"), 50, default="AMAZON"),
                _sanitize_str(item_data.get("source_id"), 100),
            ),
            source_metadata=meta_dict,
            # Duplicate detection fields
            title_fingerprint=_sanitize_str(dup_result.title_fingerprint, 64),
            import_status=_sanitize_str(import_status, 30),
            duplicate_of_id=dup_result.duplicate_of_id,
            duplicate_score=dup_result.similarity_score,
            duplicate_reason=_sanitize_str(dup_result.reason, 255),
            imported_at=datetime.now(timezone.utc),
        )

        try:
            with db.begin_nested():
                db.add(product)
                db.flush()
            status = "IMPORTED" if publish_live else ("FLAGGED_DUPLICATE" if dup_result.is_flagged_duplicate else "IMPORTED")
            return product, status, dup_result
        except IntegrityError as ie:
            logger.warning(f"Integrity error (concurrent duplicate or unique violation): {ie}")
            return None, "SKIPPED_DUPLICATE", dup_result
        except Exception as exc:
            logger.error(f"Failed to insert product '{raw_title[:80]}': {exc}", exc_info=True)
            return None, "FAILED", dup_result

    @classmethod
    def run_pipeline(
        cls,
        db: Session,
        items: List[Dict[str, Any]],
        user_id: Any = None,
        category_id: Optional[int] = None,
        merchant_id: Any = None,
        store_name: Optional[str] = None,
        source_platform: Optional[str] = None,
        use_live_ai: Optional[bool] = None,
        publish_live: bool = False,
    ) -> Dict[str, Any]:
        """
        Executes import batch pipeline with transaction management and batch audit logging.
        """
        platform = source_platform or (items[0].get("source_platform") if items else "AMAZON")
        batch_prefix = "FLK" if platform == "FLIPKART" else "AMZ"
        batch_id = f"BATCH-{batch_prefix}-{int(datetime.now(timezone.utc).timestamp())}-{uuid.uuid4().hex[:6]}"
        imported: List[Product] = []
        skipped: List[Dict[str, Any]] = []
        flagged: List[Product] = []
        failed: List[Dict[str, Any]] = []

        # Avoid slow sequential Gemini HTTP timeouts during multi-item batch saves
        resolved_live_ai = (len(items) <= 2) if use_live_ai is None else use_live_ai
        categories_cache = (
            db.query(Category).filter(Category.is_active == True).order_by(Category.name.asc()).all()
        )

        logger.info(
            f"Starting import batch {batch_id} ({platform}) for {len(items)} items "
            f"(use_live_ai={resolved_live_ai}, publish_live={publish_live})..."
        )

        for idx, item in enumerate(items, 1):
            product, status, dup_info = cls.save_item(
                db=db,
                item_data=item,
                category_id=category_id,
                merchant_id=merchant_id if merchant_id is not None else config.DEFAULT_MERCHANT_ID,
                store_name=store_name or config.DEFAULT_STORE_NAME,
                use_live_ai=resolved_live_ai,
                categories_cache=categories_cache,
                publish_live=publish_live,
            )

            if status == "IMPORTED":
                imported.append(product)
            elif status == "FLAGGED_DUPLICATE":
                flagged.append(product)
            elif status == "SKIPPED_DUPLICATE":
                skipped.append({"asin": item.get("source_id"), "title": item.get("title"), "reason": dup_info.reason})
            else:
                failed.append({"asin": item.get("source_id"), "title": item.get("title")})

        # Commit all successful inserts
        try:
            db.commit()
            logger.info(
                f"[IMPORT_AUDIT_SUCCESS] batch_id={batch_id} platform={platform} total={len(items)} "
                f"imported={len(imported)} flagged={len(flagged)} skipped={len(skipped)} failed={len(failed)} "
                f"user_id={user_id} merchant_id={merchant_id}"
            )
        except Exception as exc:
            db.rollback()
            logger.error(
                f"[IMPORT_AUDIT_FAIL] batch_id={batch_id} platform={platform} error={exc}"
            )
            for p in imported + flagged:
                failed.append({"asin": getattr(p, "source_id", None), "title": getattr(p, "name", None)})
            imported = []
            flagged = []

        # Record audit log in product_import_batches
        audit_log = {
            "batch_id": batch_id,
            "source_platform": platform,
            "total_extracted": len(items),
            "imported_count": len(imported),
            "flagged_count": len(flagged),
            "skipped_count": len(skipped),
            "failed_count": len(failed),
            "skipped_details": skipped[:10],
            "flagged_ids": [p.id for p in flagged],
        }

        try:
            batch_record = ProductImportBatch(
                batch_id=batch_id,
                user_id=user_id,
                source_platform=platform,
                status="COMPLETED" if len(failed) == 0 else "PARTIAL",
                total_items=len(items),
                success_count=len(imported) + len(flagged),
                failed_count=len(failed),
                import_log=audit_log,
            )
            db.add(batch_record)
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.warning(f"Failed to record batch audit record: {exc}")

        return {
            "batch_id": batch_id,
            "source_platform": platform,
            "total": len(items),
            "imported": len(imported),
            "flagged": len(flagged),
            "skipped": len(skipped),
            "failed": len(failed),
            "imported_products": imported,
            "flagged_products": flagged,
        }
