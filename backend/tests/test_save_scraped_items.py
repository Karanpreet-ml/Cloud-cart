"""
Tests for bulk saving scraped items (`POST /api/v1/imports/save-scraped-items` & ImportPipeline).
Verifies:
1. Saving 60 scraped clothing items completes rapidly without Gemini rate-limit/timeout errors.
2. Field truncation/sanitization and currency string parsing prevent PostgreSQL errors.
3. Intra-batch duplicate ASINs are isolated by savepoints without rolling back other items.
4. All saved items stay strictly unpublished (`is_active=False`) until manual approval.
"""
import time
import uuid
from fastapi.testclient import TestClient

from app.main import app
from app.core.security import create_access_token
from app.db.session import SessionLocal
from app.models.import_batch import ProductImportBatch
from app.models.product import Product
from app.models.user import User

client = TestClient(app)


def _get_admin_headers(db):
    admin = db.query(User).filter(User.role == "ADMIN").first()
    if not admin:
        admin = db.query(User).filter(User.is_administrator == True).first()
    assert admin is not None, "Expected an admin user in database for test"
    token, _, _ = create_access_token(subject=admin.id, role="ADMIN", email=admin.email)
    return {"Authorization": f"Bearer {token}"}


def test_save_60_scraped_clothing_items_fast_and_isolated():
    db = SessionLocal()
    run_tag = uuid.uuid4().hex[:8].upper()
    batch_id = None
    created_source_ids = []
    try:
        headers = _get_admin_headers(db)

        items = []
        for idx in range(60):
            asin = f"B0TEST{run_tag}{idx:02d}"[:20]
            created_source_ids.append(asin)
            items.append(
                {
                    "source_platform": "AMAZON",
                    "source_id": asin,
                    "source_url": f"https://www.amazon.in/dp/{asin}?" + ("ref=sr_1_1&" * 120),
                    "title": (
                        f"Mens Printed T-Shirt Cotton Casual Summer Tee Variant {run_tag}-{idx} "
                        + ("Premium Regular Fit " * 12)
                    ),
                    "price": "₹481" if idx % 2 == 0 else 599,
                    "original_price": "₹1,599",
                    "brand": f"BrandTest{run_tag}-" + ("X" * 100),
                    "image_url": "https://m.media-amazon.com/images/I/test-tshirt.jpg?" + ("q=80&" * 120),
                    "rating": 6.5 if idx == 0 else 4.3,
                    "reviews_count": "1,240",
                }
            )

        # Duplicate item at the end (same ASIN as item 0) to verify savepoint isolation
        items.append(dict(items[0]))

        t0 = time.monotonic()
        resp = client.post(
            "/api/v1/imports/save-scraped-items",
            json={"items": items, "source_platform": "AMAZON"},
            headers=headers,
        )
        elapsed = time.monotonic() - t0

        assert resp.status_code == 201, resp.text
        data = resp.json()
        batch_id = data["batch_id"]

        assert elapsed < 10.0, f"Bulk save of 60 items took too long: {elapsed:.2f}s"
        assert data["total_extracted"] == 61
        assert data["imported_count"] + data["flagged_count"] == 60
        assert data["skipped_count"] == 1
        assert data["failed_count"] == 0

        saved_rows = db.query(Product).filter(Product.source_id.in_(created_source_ids)).all()
        assert len(saved_rows) == 60
        for row in saved_rows:
            assert row.is_active is False
            assert len(row.name) <= 200
            assert len(row.source_url or "") <= 500
            assert len(row.image_url or "") <= 500
            assert len(row.brand or "") <= 100
    finally:
        if created_source_ids:
            db.query(Product).filter(Product.source_id.in_(created_source_ids)).delete(synchronize_session=False)
        if batch_id:
            db.query(ProductImportBatch).filter(ProductImportBatch.batch_id == batch_id).delete(synchronize_session=False)
        db.commit()
        db.close()


def test_manual_selection_save_draft_vs_publish_live():
    db = SessionLocal()
    run_tag = uuid.uuid4().hex[:8].upper()
    asin_draft = f"B0DRFT{run_tag}"[:20]
    asin_live = f"B0LIVE{run_tag}"[:20]
    batches = []
    try:
        headers = _get_admin_headers(db)

        # 1. Save Draft (publish_live=False)
        resp_save = client.post(
            "/api/v1/imports/save-scraped-items",
            json={
                "source_platform": "AMAZON",
                "publish_live": False,
                "items": [
                    {
                        "source_platform": "AMAZON",
                        "source_id": asin_draft,
                        "source_url": f"https://www.amazon.in/dp/{asin_draft}",
                        "title": f"Chelsea Ankle Boots Draft {run_tag}",
                        "price": 997,
                        "image_url": "https://m.media-amazon.com/images/I/boot1.jpg",
                    }
                ],
            },
            headers=headers,
        )
        assert resp_save.status_code == 201, resp_save.text
        batches.append(resp_save.json()["batch_id"])
        draft_row = db.query(Product).filter(Product.source_id == asin_draft).first()
        assert draft_row is not None
        assert draft_row.is_active is False
        assert draft_row.import_status == "PENDING_REVIEW"

        # 2. Publish Live (publish_live=True)
        resp_live = client.post(
            "/api/v1/imports/save-scraped-items",
            json={
                "source_platform": "AMAZON",
                "publish_live": True,
                "items": [
                    {
                        "source_platform": "AMAZON",
                        "source_id": asin_live,
                        "source_url": f"https://www.amazon.in/dp/{asin_live}",
                        "title": f"Chelsea Leather Boots Live {run_tag}",
                        "price": 949,
                        "image_url": "https://m.media-amazon.com/images/I/boot2.jpg",
                    }
                ],
            },
            headers=headers,
        )
        assert resp_live.status_code == 201, resp_live.text
        batches.append(resp_live.json()["batch_id"])
        live_row = db.query(Product).filter(Product.source_id == asin_live).first()
        assert live_row is not None
        assert live_row.is_active is True
        assert live_row.import_status == "APPROVED"

        # 3. Promoting a previously saved draft directly to Live
        resp_promote = client.post(
            "/api/v1/imports/save-scraped-items",
            json={
                "source_platform": "AMAZON",
                "publish_live": True,
                "items": [
                    {
                        "source_platform": "AMAZON",
                        "source_id": asin_draft,
                        "source_url": f"https://www.amazon.in/dp/{asin_draft}",
                        "title": f"Chelsea Ankle Boots Draft {run_tag}",
                        "price": 997,
                    }
                ],
            },
            headers=headers,
        )
        assert resp_promote.status_code == 201, resp_promote.text
        batches.append(resp_promote.json()["batch_id"])
        db.expire_all()
        promoted = db.query(Product).filter(Product.source_id == asin_draft).first()
        assert promoted.is_active is True
        assert promoted.import_status == "APPROVED"
    finally:
        db.query(Product).filter(Product.source_id.in_([asin_draft, asin_live])).delete(synchronize_session=False)
        if batches:
            db.query(ProductImportBatch).filter(ProductImportBatch.batch_id.in_(batches)).delete(synchronize_session=False)
        db.commit()
        db.close()
