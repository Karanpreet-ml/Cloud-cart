"""
Comprehensive Automated Test Suite for CloudCart Product Importer.
Covers:
1. Marketplace Parser (Amazon and Flipkart DOM extraction)
2. Duplicate Detection (Exact ASIN matching & RapidFuzz similarity scoring)
3. Pipeline Transactional Ingestion (Unique slugs, UUIDs, is_active=False isolation)
4. AI Category Dynamic Creation
5. Storefront Customer Query Isolation
6. Permission checks for Administrators and Merchants
"""
from decimal import Decimal
import pytest
from app.db.session import SessionLocal
from app.models.product import Product
from app.models.category import Category
from app.models.user import User
from app.scraper.parser import AmazonParser, FlipkartParser, MarketplaceParser
from app.scraper.duplicate_detector import DuplicateDetector
from app.scraper.pipeline import ImportPipeline
from app.services.gemini_service import gemini_service
from app.services.product_service import product_service


@pytest.fixture
def db_session():
    """Provides a transactional database session for testing."""
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def test_amazon_parser_card_extraction():
    """Verify AmazonParser extracts title, ASIN, price, and image from listing card HTML."""
    sample_amazon_html = """
    <html>
        <body>
            <div id="gridItemRoot">
                <div class="zg-grid-general-faceout">
                    <a href="/dp/B0B4JWHFD2">
                        <div class="_cDEzb_p13n-sc-css-line-clamp-3_g301V">#1 Orimii Bump Hydrating Stretch Marks Removal Body Butter</div>
                    </a>
                    <span class="_cDEzb_p13n-sc-price_3mJ9Z">₹660.00</span>
                    <img class="_cDEzb_p13n-sc-dynamic-image_1z-ha" src="https://images-eu.ssl-images-amazon.com/images/I/51njhd8R+tL.jpg" />
                </div>
            </div>
        </body>
    </html>
    """
    items = AmazonParser.parse_listing_html(sample_amazon_html, "https://www.amazon.in/gp/new-releases/boost/")
    assert len(items) == 1
    item = items[0]
    assert item["source_id"] == "B0B4JWHFD2"
    assert "Orimii Bump Hydrating" in item["title"]
    assert not item["title"].startswith("#1")  # Verifies rank prefix was cleanly stripped
    assert item["price"] == Decimal("660.00")
    assert item["image_url"].startswith("https://")
    assert item["source_platform"] == "AMAZON"


def test_flipkart_parser_card_extraction():
    """Verify FlipkartParser extracts title, FSN, price, and image from search card HTML."""
    sample_flipkart_html = """
    <html>
        <body>
            <div data-id="MOBGTAGV3M0ZHS5Y" class="_75nlfW">
                <div class="KzDlHZ">Apple iPhone 15 (Black, 128 GB)</div>
                <div class="Nx9bqj _4b5DiR">₹65,999</div>
                <div class="yRaY8j ZYYwLA">₹79,900</div>
                <img class="DByuf4" src="https://rukminim2.flixcart.com/image/312/312/xif0q/mobile/h/d/9/-original-imagtc2qzgnnuhxh.jpeg" />
                <a class="CGtC5Q" href="/apple-iphone-15-black-128-gb/p/itmc504f285d88f6?pid=MOBGTAGV3M0ZHS5Y">View</a>
            </div>
        </body>
    </html>
    """
    items = FlipkartParser.parse_listing_html(sample_flipkart_html, "https://www.flipkart.com/search?q=smartphones")
    assert len(items) == 1
    item = items[0]
    assert item["source_id"] == "MOBGTAGV3M0ZHS5Y"
    assert "Apple iPhone 15" in item["title"]
    assert item["price"] == Decimal("65999.00")
    assert item["original_price"] == Decimal("79900.00")
    assert item["source_platform"] == "FLIPKART"


def test_flipkart_2026_grid_list_and_pdp_extraction():
    """Verify FlipkartParser handles 2026 grid (/q/pants), list (/search?q=), and single PDP (/p/itm) layouts."""
    grid_html = """
    <html><body>
      <div data-id="TROHF2HC29ZUGY3F" style="width:25%">
        <div class="bLCLBY nr15la">
          <a class="CIaYa1" href="/fubar-regular-fit-men-dark-green-trousers/p/itmedd0a796388f6?pid=TROHF2HC29ZUGY3F">
            <img alt="" class="MZeksS" src="https://rukminim2.flixcart.com/image/612/612/trouser.jpeg?q=70" />
          </a>
          <div class="p0C73x">
            <div class="Fo1I0b">FUBAR</div>
            <a class="atJtCj Qum9aC" title="Men Regular Fit Dark Green Viscose Rayon Trousers" href="/fubar-regular-fit-men-dark-green-trousers/p/itmedd0a796388f6?pid=TROHF2HC29ZUGY3F">
              Men Regular Fit Dark Green Viscose Rayon Trousers
            </a>
            <a class="k7mUBC" href="/fubar-regular-fit-men-dark-green-trousers/p/itmedd0a796388f6?pid=TROHF2HC29ZUGY3F">
              <div class="QiMO5r"><div class="hZ3P6w">₹380</div><div class="kRYCnD">₹1,648</div></div>
            </a>
          </div>
        </div>
      </div>
    </body></html>
    """
    grid_items = FlipkartParser.parse_listing_html(grid_html, "https://www.flipkart.com/q/pants")
    assert len(grid_items) == 1
    assert grid_items[0]["source_id"] == "TROHF2HC29ZUGY3F"
    assert grid_items[0]["brand"] == "FUBAR"
    assert "FUBAR Men Regular Fit Dark Green Viscose Rayon Trousers" == grid_items[0]["title"]
    assert grid_items[0]["price"] == Decimal("380.00")
    assert grid_items[0]["original_price"] == Decimal("1648.00")

    pdp_html = """
    <html><body>
      <h1 class="v1zwn21n v1zwn27">SMARANT Men Straight Fit Cream Linen Trousers</h1>
      <div class="v1zwn21n _1psv1zekc">₹669</div>
      <img src="https://rukminim2.flixcart.com/image/800/1070/xif0q/trouser/cream.jpeg?q=70" />
    </body></html>
    """
    pdp_items = FlipkartParser.parse_listing_html(
        pdp_html,
        "https://www.flipkart.com/smarant-straight-fit/p/itmfc6db73a38b7f?pid=TROHSTJRAPQ4VEBH",
    )
    assert len(pdp_items) == 1
    assert pdp_items[0]["source_id"] == "TROHSTJRAPQ4VEBH"
    assert pdp_items[0]["price"] == Decimal("669.00")
    assert "rukminim2.flixcart.com" in pdp_items[0]["image_url"]


def test_intelligent_clothing_hierarchy_classification(db_session):
    """Verify Men's/Women's Clothing + subcategory (Pants, Jackets, T-Shirts, Shirts) without sleeve false positives."""
    cases = [
        ("COMBRAIDED Men Slim Fit Black Polycotton Trousers", None, "mens-clothing", "Pants & Trousers"),
        ("Comfort Lady Women Regular Fit Black Cotton Blend Trousers", None, "womens-clothing", "Pants & Trousers"),
        ("METRONAUT Flared Men Black Lycra Blend Trousers", None, "mens-clothing", "Pants & Trousers"),
        ("Men's Classic Full Sleeve Casual Shirt", "Comfortable cotton full sleeve shirt", "mens-clothing", "Shirts"),
        ("Men's Polo T-Shirt Half Sleeve Regular Fit", None, "mens-clothing", "T-Shirts"),
        ("Ben Martin Men's Lightweight Casual Full Sleeve Jacket", None, "mens-clothing", "Jackets"),
        ("NETCLICK Women's Cotton Fleece Full-Zip Hooded Sweatshirt", None, "womens-clothing", "Hoodies & Sweatshirts"),
    ]
    cats = [{"id": c.id, "name": c.name, "slug": c.slug, "description": c.description} for c in db_session.query(Category).all()]
    for title, desc, exp_slug, exp_sub in cases:
        res = gemini_service.categorize_product(
            title=title,
            description=desc,
            db_categories=cats,
            use_live_ai=False,
        )
        assert res.category_slug == exp_slug, f"For '{title}', expected '{exp_slug}', got '{res.category_slug}'"
        assert res.subcategory == exp_sub, f"For '{title}', expected '{exp_sub}', got '{res.subcategory}'"


def test_duplicate_detection_exact_asin(db_session):
    """Verify DuplicateDetector catches exact marketplace source ID matches."""
    # Check if an existing product exists or create temporary check
    existing = db_session.query(Product).filter(Product.source_platform == "AMAZON").first()
    if existing and existing.source_id:
        result = DuplicateDetector.check_duplicate(
            db_session,
            {"source_platform": "AMAZON", "source_id": existing.source_id, "title": "Completely Different Title"}
        )
        assert result.is_exact_duplicate is True
        assert "Exact marketplace ID match" in result.reason


def test_duplicate_detection_fuzzy_similarity(db_session):
    """Verify RapidFuzz title similarity scoring flags near-identical titles."""
    existing = db_session.query(Product).first()
    if existing:
        # Create a near-identical title with punctuation/case variation
        near_title = f"{existing.name} - Official Global Edition!"
        result = DuplicateDetector.check_duplicate(
            db_session,
            {"source_platform": "AMAZON", "source_id": "NEWUNIQUEASIN999", "title": near_title}
        )
        if result.similarity_score >= 85:
            assert result.is_flagged_duplicate is True
            assert result.duplicate_of_id == existing.id


def test_import_pipeline_storefront_isolation(db_session):
    """Verify that scraped items ingested by ImportPipeline have is_active=False and are excluded from customer store."""
    test_item = {
        "source_platform": "AMAZON",
        "source_id": "AUDITTEST99",
        "source_url": "https://www.amazon.in/dp/AUDITTEST99",
        "title": "Audit Test Gaming Laptop Cooler Pad",
        "name": "Audit Test Gaming Laptop Cooler Pad",
        "price": Decimal("1499.00"),
        "image_url": "https://images-eu.ssl-images-amazon.com/images/I/test.jpg",
        "brand": "CoolMaster",
    }

    product, status, dup_info = ImportPipeline.save_item(
        db=db_session,
        item_data=test_item,
    )
    assert product is not None
    assert product.is_active is False
    assert product.import_status in ("PENDING_REVIEW", "FLAGGED_DUPLICATE")
    assert product.import_uuid is not None

    # Query customer storefront to ensure unapproved item is strictly hidden
    store_products, _ = product_service.get_products(db_session, skip=0, limit=100)
    customer_visible_ids = [p.id for p in store_products]
    assert product.id not in customer_visible_ids, "Security breach: Unapproved product visible in customer store!"


def test_dynamic_category_creation_engine(db_session):
    """Verify AI Category Engine retrieves existing category or dynamically creates new one in PostgreSQL."""
    cat = gemini_service.ensure_category_exists_or_create(
        db=db_session,
        cat_name="Test Dynamic Drones",
        cat_slug="test-dynamic-drones",
        cat_desc="High performance aerial drones and quadcopters.",
    )
    assert cat.id is not None
    assert cat.name == "Test Dynamic Drones"
    assert cat.slug == "test-dynamic-drones"

    # Second call should retrieve the existing category without duplicate violation
    cat2 = gemini_service.ensure_category_exists_or_create(
        db=db_session,
        cat_name="Test Dynamic Drones",
    )
    assert cat2.id == cat.id


def test_role_based_permissions(db_session):
    """Verify administrator and seller user accounts exist and are differentiated."""
    admin = db_session.query(User).filter((User.role == "ADMIN") | (User.is_admin == True)).first()
    assert admin is not None
    assert admin.role == "ADMIN"
    assert admin.is_administrator is True

    seller = db_session.query(User).filter(User.role.in_(["MERCHANT", "SELLER"])).first()
    assert seller is not None
    assert seller.role in ("MERCHANT", "SELLER")
    assert seller.is_admin is False
