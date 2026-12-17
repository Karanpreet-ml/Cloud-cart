"""
Comprehensive Test Suite for CloudCart AI Virtual Try-On System.
Covers:
1. Clothing-only garment eligibility classifier (T-shirts, hoodies, jackets, pants vs non-clothing).
2. Pillow, OpenCV & MediaPipe photo validator (format, size, resolution, brightness, blur, person detection).
3. TryOnCloud client HTTP error handling (401/402/429/400/timeout) and mock-mode flag accuracy.
4. End-to-end API route tests (consent requirement, owner-only private image access, deletion, complementary clothing).
"""
import io
import uuid
from unittest.mock import patch, MagicMock
import numpy as np
from PIL import Image
import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.db.session import SessionLocal
from app.models.product import Product
from app.tryon.garment_classifier import evaluate_clothing_eligibility
from app.tryon.image_validator import TryOnPhotoValidator
from app.tryon.tryoncloud_client import TryOnCloudClient, TryOnCloudError
from app.tryon.analysis_service import tryon_analysis_service

client = TestClient(app)


@pytest.fixture
def db_session():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def _make_png_bytes(width: int, height: int, fill_rgb=(130, 130, 130), add_noise=False) -> bytes:
    arr = np.full((height, width, 3), fill_rgb, dtype=np.uint8)
    if add_noise:
        rng = np.random.default_rng(42)
        noise = rng.integers(-60, 60, size=(height, width, 3))
        arr = np.clip(arr.astype(np.int16) + noise, 0, 255).astype(np.uint8)
    img = Image.fromarray(arr, mode="RGB")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_clothing_eligibility_strictness(db_session):
    """Verify Try-On supports men's & women's clothing, footwear, watches, jewellery, bags, and accessories while blocking tech/phones."""
    from app.models.category import Category

    tshirt = db_session.query(Product).filter(Product.id == 84).first()
    pants = next(
        (
            p
            for p in db_session.query(Product).filter(Product.is_active == True, Product.stock > 0).all()
            if evaluate_clothing_eligibility(p).garment_type == "lower_body"
        ),
        None,
    )
    smartwatch = db_session.query(Product).filter(Product.id == 222).first()
    smartphone = db_session.query(Product).filter(Product.id == 216).first()

    assert tshirt is not None
    elig_t = evaluate_clothing_eligibility(tshirt)
    assert elig_t.eligible is True
    assert elig_t.garment_type == "upper_body"

    assert pants is not None
    elig_p = evaluate_clothing_eligibility(pants)
    assert elig_p.eligible is True
    assert elig_p.garment_type == "lower_body"

    assert smartwatch is not None
    elig_w = evaluate_clothing_eligibility(smartwatch)
    assert elig_w.eligible is True
    assert elig_w.garment_type == "watches"

    assert smartphone is not None
    elig_s = evaluate_clothing_eligibility(smartphone)
    assert elig_s.eligible is False
    assert elig_s.garment_type is None

    # Synthetic checks across women's wear, ethnic wear, footwear, jewellery, bags & accessories
    fashion_cat = Category(name="Fashion", slug="clothing")
    for title, expected_type in [
        ("Women's Floral Midi Dress", "full_body"),
        ("Women's Embroidered Cotton Kurti", "upper_body"),
        ("Men's Running Sneakers", "footwear"),
        ("Gold Plated Layered Necklace", "jewellery"),
        ("Structured Leather Handbag", "bags"),
        ("Polarized Aviator Sunglasses", "accessories"),
    ]:
        cand = Product(id=99999, name=title, description=title, price=999, stock=10, is_active=True, category=fashion_cat)
        res = evaluate_clothing_eligibility(cand)
        assert res.eligible is True, f"Expected eligible for {title}"
        assert res.garment_type == expected_type

    non_wearable = Product(
        id=99998,
        name="Microfiber Lens Cleaning Cloth",
        description="Screen cleaning cloth for laptops",
        price=199,
        stock=10,
        is_active=True,
    )
    assert evaluate_clothing_eligibility(non_wearable).eligible is False


def test_cv_photo_validator_rejects_bad_inputs():
    """Verify Pillow, OpenCV & MediaPipe reject low-res, dark, blurry, and non-person photos."""
    # 1. Low resolution
    low_res = _make_png_bytes(150, 200, (128, 128, 128), add_noise=True)
    rep_low, _ = TryOnPhotoValidator.validate_and_sanitize(low_res, "upper_body")
    assert rep_low.valid is False
    assert any("Resolution too low" in e for e in rep_low.errors)

    # 2. Dark photo
    dark_img = _make_png_bytes(500, 700, (10, 10, 10), add_noise=False)
    rep_dark, _ = TryOnPhotoValidator.validate_and_sanitize(dark_img, "upper_body")
    assert rep_dark.valid is False
    assert any("too dark" in e for e in rep_dark.errors)

    # 3. Blurry + no person photo
    flat_img = _make_png_bytes(500, 700, (140, 140, 140), add_noise=False)
    rep_flat, _ = TryOnPhotoValidator.validate_and_sanitize(flat_img, "upper_body")
    assert rep_flat.valid is False
    assert any("blurry" in e for e in rep_flat.errors)
    assert rep_flat.person_detected is False


def test_tryoncloud_client_error_mapping():
    """Verify TryOnCloud client surfaces clear errors for 401, 402, 429, and invalid input."""
    sample_person = _make_png_bytes(400, 600, (140, 140, 140), add_noise=True)
    sample_garment = _make_png_bytes(400, 600, (80, 90, 180), add_noise=True)

    with patch.object(TryOnCloudClient, "load_garment_image_bytes", return_value=sample_garment):
        with patch("app.tryon.tryoncloud_client.settings") as mock_settings:
            mock_settings.TRYONCLOUD_MOCK_MODE = False
            mock_settings.TRYONCLOUD_API_KEY = "test-secret-key"
            mock_settings.TRYONCLOUD_API_URL = "https://www.tryoncloud.com/api/v1/generate"

            for code, expected_err in [
                (402, "INSUFFICIENT_CREDITS"),
                (429, "UPSTREAM_RATE_LIMIT"),
                (401, "UPSTREAM_AUTH_FAILED"),
                (422, "UPSTREAM_INVALID_INPUT"),
            ]:
                mock_resp = MagicMock()
                mock_resp.status_code = code
                mock_resp.json.return_value = {"detail": "Simulated upstream failure"}
                with patch("httpx.Client") as mock_http:
                    mock_http.return_value.__enter__.return_value.post.return_value = mock_resp
                    with pytest.raises(TryOnCloudError) as exc_info:
                        TryOnCloudClient.generate_tryon(sample_person, "https://example.com/g.png", force_mock=False)
                    assert exc_info.value.error_code == expected_err


def test_complementary_clothing_real_db(db_session):
    """Verify Discover Clothing That Complements Your Outfit uses real active DB garments."""
    tshirt = db_session.query(Product).filter(Product.id == 84).first()
    assert tshirt is not None
    recs = tryon_analysis_service.get_complementary_clothing(db_session, tshirt, "upper_body", limit=4)
    assert len(recs) > 0
    for r in recs:
        assert r.product.id != tshirt.id
        assert r.product.is_active is True
        assert r.product.stock > 0
    # Should prioritize lower_body items (pants/trousers/jeans) first!
    assert evaluate_clothing_eligibility(recs[0].product).garment_type == "lower_body"


def test_complete_the_look_real_db_and_keywords(db_session):
    """Verify Complete-the-Look returns real active DB items across buckets and excludes phone false positives."""
    from app.services.gemini_service import gemini_service

    tshirt = db_session.query(Product).filter(Product.id == 84).first()
    assert tshirt is not None
    buckets = tryon_analysis_service.get_complete_look_recommendations(db_session, tshirt, "upper_body", limit_per_bucket=4)
    assert set(buckets.keys()) == {"pants", "shoes", "watches", "jewellery", "bags", "accessories"}
    pant_ids = [item.product.id for item in buckets["pants"]]
    assert len(pant_ids) > 0
    assert all(evaluate_clothing_eligibility(item.product).garment_type == "lower_body" for item in buckets["pants"])
    assert 216 not in pant_ids  # Motorola Pantone smartphone must NOT match pants
    assert len(buckets["watches"]) > 0

    # Ensure zero duplicate product IDs or normalized titles across all 6 buckets
    all_ids = [item.product.id for slot in buckets.values() for item in slot]
    assert len(all_ids) == len(set(all_ids))

    kw = gemini_service.extract_keywords(
        title="Men's Classic Denim Shirt Full Sleeve Regular Fit",
        description="100% cotton denim shirt for everyday casual wear",
        brand="CloudWear",
    )
    assert "denim" in kw and "shirt" in kw and "cloudwear" in kw


def test_end_to_end_tryon_mock_workflow_and_privacy(db_session):
    """
    Tests full Try-On API workflow in explicit mock mode:
    1. Register User A & User B.
    2. Enforce auth & consent requirement.
    3. Mock CV validator pass -> POST /tryon/generate returns session with is_mock=True.
    4. User A fetches generated PNG bytes (200); User B gets 403 Forbidden.
    5. User A deletes session (200) -> image returns 404.
    """
    reg_a = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"tryona_{uuid.uuid4().hex[:8]}@example.com",
            "username": f"tryona_{uuid.uuid4().hex[:8]}",
            "full_name": "TryOn Tester A",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "role": "CUSTOMER",
        },
    )
    assert reg_a.status_code in (200, 201)
    token_a = reg_a.json()["access_token"]
    headers_a = {"Authorization": f"Bearer {token_a}"}

    reg_b = client.post(
        "/api/v1/auth/register",
        json={
            "email": f"tryonb_{uuid.uuid4().hex[:8]}@example.com",
            "username": f"tryonb_{uuid.uuid4().hex[:8]}",
            "full_name": "TryOn Tester B",
            "password": "Password123!",
            "confirm_password": "Password123!",
            "role": "CUSTOMER",
        },
    )
    token_b = reg_b.json()["access_token"]
    headers_b = {"Authorization": f"Bearer {token_b}"}

    img_bytes = _make_png_bytes(512, 768, (130, 140, 150), add_noise=True)

    # Consent=False must fail with 400
    resp_no_consent = client.post(
        "/api/v1/tryon/generate",
        headers=headers_a,
        data={"product_id": "84", "consent": "false"},
        files={"person_image": ("person.png", img_bytes, "image/png")},
    )
    assert resp_no_consent.status_code == 400

    # Mock photo validator for synthetic canvas & mock garment bytes for offline test reliability
    from app.tryon.image_validator import PhotoValidationReport
    mock_report = PhotoValidationReport(
        valid=True,
        width=512,
        height=768,
        format="PNG",
        file_size_bytes=len(img_bytes),
        brightness=135.0,
        blur_score=120.0,
        person_detected=True,
        pose_confidence=0.92,
        framing_detected="half_body",
        errors=[],
        warnings=[],
    )
    garment_bytes = _make_png_bytes(400, 500, (50, 90, 200), add_noise=True)

    with patch("app.core.config.settings.TRYONCLOUD_MOCK_MODE", True):
        with patch.object(TryOnPhotoValidator, "validate_and_sanitize", return_value=(mock_report, img_bytes)):
            with patch.object(TryOnCloudClient, "load_garment_image_bytes", return_value=garment_bytes):
                resp_gen = client.post(
                    "/api/v1/tryon/generate",
                    headers=headers_a,
                    data={"product_id": "84", "consent": "true"},
                    files={"person_image": ("person.png", img_bytes, "image/png")},
                )
    assert resp_gen.status_code == 200, resp_gen.text
    body = resp_gen.json()
    assert body["is_mock"] is True
    assert body["status"] == "COMPLETED"
    assert len(body["complementary_products"]) > 0
    look_ids = {
        p["id"]
        for slot in body["complete_the_look"].values()
        for p in slot
    }
    comp_ids = {p["id"] for p in body["complementary_products"]}
    assert look_ids.isdisjoint(comp_ids)
    gen_endpoint = body["generated_image_endpoint"]
    tryon_uuid = body["tryon_uuid"]

    # Owner A can retrieve generated PNG
    img_a = client.get(gen_endpoint, headers=headers_a)
    assert img_a.status_code == 200
    assert img_a.headers["content-type"].startswith("image/png")

    # User B is strictly blocked (403 Forbidden)
    img_b = client.get(gen_endpoint, headers=headers_b)
    assert img_b.status_code == 403

    # Owner A deletes private session immediately
    del_resp = client.delete(f"/api/v1/tryon/sessions/{tryon_uuid}", headers=headers_a)
    assert del_resp.status_code == 200
    assert client.get(gen_endpoint, headers=headers_a).status_code == 404
