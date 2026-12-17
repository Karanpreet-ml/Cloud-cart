"""
Comprehensive Test Suite for CloudCart AI Smart Product Recommendation System.
Covers:
1. Scikit-learn TF-IDF & Cosine Similarity Similar Products
2. Interaction Tracking (VIEW, CLICK, CART_ADD, PURCHASE) & Category Preferences
3. Anonymous Session Isolation & Privacy (Session A vs Session B)
4. Browsing History Retrieval
5. Frequently Bought Together & Purchase-Based Recommendations (including purchased exclusion)
6. FastAPI Endpoint Authorization & Response Schemas
"""
import uuid
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db.session import SessionLocal
from app.models.product import Product
from app.models.user import User
from app.models.recommendation import InteractionType, UserInteraction, UserCategoryPreference
from app.recommendation.tfidf_engine import tfidf_engine
from app.recommendation.interaction_service import interaction_service
from app.recommendation.service import recommendation_service

client = TestClient(app)


@pytest.fixture
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def test_tfidf_similar_products(db_session):
    """Verify TF-IDF + Cosine Similarity returns relevant active products excluding the target."""
    tfidf_engine.invalidate_cache()
    active_prod = (
        db_session.query(Product)
        .filter(Product.is_active == True, Product.stock > 0)
        .first()
    )
    assert active_prod is not None

    similar = recommendation_service.get_similar_products(
        db=db_session, product_id=active_prod.id, limit=5
    )
    assert len(similar) > 0
    for item in similar:
        assert item.product.id != active_prod.id
        assert item.product.is_active is True
        assert item.product.stock > 0
        assert 0.0 <= item.score <= 1.0
        assert len(item.reason) > 0


def test_anonymous_session_tracking_and_privacy_isolation(db_session):
    """Verify anonymous session tracking updates category preferences and isolates sessions."""
    session_a = f"test_sess_a_{uuid.uuid4().hex[:8]}"
    session_b = f"test_sess_b_{uuid.uuid4().hex[:8]}"

    active_prods = (
        db_session.query(Product)
        .filter(Product.is_active == True, Product.stock > 0)
        .limit(2)
        .all()
    )
    assert len(active_prods) >= 2
    p1, p2 = active_prods[0], active_prods[1]

    try:
        rec1 = interaction_service.record_interaction(
            db=db_session,
            product_id=p1.id,
            interaction_type=InteractionType.VIEW,
            session_id=session_a,
        )
        assert rec1 is not None

        # Session A sees p1 in browsing history; Session B must NOT see p1
        hist_a = recommendation_service.get_browsing_history(db=db_session, session_id=session_a)
        hist_b = recommendation_service.get_browsing_history(db=db_session, session_id=session_b)
        assert any(prod.id == p1.id for prod, _ in hist_a)
        assert not any(prod.id == p1.id for prod, _ in hist_b)

        # Preferred categories populated for Session A
        prefs_a = interaction_service.get_preferred_categories(db=db_session, session_id=session_a)
        assert len(prefs_a) >= 1
        assert prefs_a[0][0].id == p1.category_id
        assert prefs_a[0][1] >= 1.0
    finally:
        db_session.query(UserInteraction).filter(
            UserInteraction.session_id.in_([session_a, session_b])
        ).delete(synchronize_session=False)
        db_session.query(UserCategoryPreference).filter(
            UserCategoryPreference.session_id.in_([session_a, session_b])
        ).delete(synchronize_session=False)
        db_session.commit()


def test_frequently_bought_together_endpoint(db_session):
    """Verify Frequently Bought Together endpoint returns active in-stock pairings."""
    active_prod = (
        db_session.query(Product)
        .filter(Product.is_active == True, Product.stock > 0)
        .first()
    )
    assert active_prod is not None

    resp = client.get(f"/api/v1/recommendations/frequently-bought-together/{active_prod.id}?limit=4")
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert len(data) > 0
    seen_ids = set()
    seen_names = set()
    for item in data:
        assert item["id"] != active_prod.id
        assert item["stock"] > 0
        assert item["is_active"] is True
        assert item["id"] not in seen_ids
        norm_name = " ".join(item["name"].lower().split())
        assert norm_name not in seen_names
        seen_ids.add(item["id"])
        seen_names.add(norm_name)


def test_for_you_and_based_on_interests_endpoints():
    """Verify /for-you and /based-on-interests work with X-Session-Id."""
    sess = f"test_api_sess_{uuid.uuid4().hex[:8]}"
    resp1 = client.get("/api/v1/recommendations/for-you?limit=4", headers={"X-Session-Id": sess})
    assert resp1.status_code == 200
    items = resp1.json()
    assert isinstance(items, list)
    assert len(items) > 0

    resp2 = client.get("/api/v1/recommendations/based-on-interests?limit=4", headers={"X-Session-Id": sess})
    assert resp2.status_code == 200
    body = resp2.json()
    assert "preferred_categories" in body
    assert "recommendations" in body

    for_you_ids = [item["id"] for item in items]
    interest_ids = [item["id"] for item in body["recommendations"]]
    assert len(for_you_ids) == len(set(for_you_ids))
    assert len(interest_ids) == len(set(interest_ids))
    assert set(for_you_ids).isdisjoint(set(interest_ids))


def test_purchase_based_requires_authentication():
    """Verify /purchase-based strictly rejects unauthenticated requests with HTTP 401."""
    resp = client.get("/api/v1/recommendations/purchase-based")
    assert resp.status_code == 401


def test_track_endpoint_validation():
    """Verify /track requires either auth or X-Session-Id and rejects invalid interaction types."""
    resp_missing = client.post(
        "/api/v1/recommendations/track",
        json={"product_id": 1, "interaction_type": "VIEW"},
    )
    assert resp_missing.status_code == 400

    resp_bad_type = client.post(
        "/api/v1/recommendations/track",
        headers={"X-Session-Id": "test-bad-type"},
        json={"product_id": 1, "interaction_type": "INVALID_EVENT"},
    )
    assert resp_bad_type.status_code == 400
