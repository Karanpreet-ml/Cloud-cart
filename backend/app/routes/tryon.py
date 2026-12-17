import uuid
import logging
from datetime import datetime, timedelta, timezone
from typing import List

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.db.session import get_db
from app.models.product import Product
from app.models.tryon import VirtualTryOnSession
from app.models.user import User
from app.routes.deps import get_current_active_user
from app.routes.recommendations import _to_recommended_item
from app.schemas.tryon import (
    CompleteLookBuckets,
    OutfitAnalysisPayload,
    PhotoValidationResponse,
    TryOnEligibilityResponse,
    TryOnSessionResponse,
)
from app.tryon import (
    TryOnCloudError,
    TryOnPhotoValidator,
    evaluate_clothing_eligibility,
    tryon_analysis_service,
    tryon_storage,
    tryoncloud_client,
)

logger = logging.getLogger("cloudcart.routes.tryon")

router = APIRouter(prefix="/tryon", tags=["AI Virtual Try-On"])


@router.get(
    "/eligibility/{product_id}",
    response_model=TryOnEligibilityResponse,
    summary="Check whether a product supports AI Virtual Try-On (clothing only)",
)
def check_tryon_eligibility(product_id: int, db: Session = Depends(get_db)):
    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id, Product.is_active == True)
        .first()
    )
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Active product #{product_id} not found.",
        )

    elig = evaluate_clothing_eligibility(product)
    return TryOnEligibilityResponse(
        product_id=product.id,
        eligible=elig.eligible,
        garment_type=elig.garment_type,
        garment_label=elig.garment_label,
        photo_requirements=elig.photo_requirements,
        reason=elig.reason,
        mock_mode=settings.TRYONCLOUD_MOCK_MODE,
    )


@router.post(
    "/validate-photo",
    response_model=PhotoValidationResponse,
    summary="Validate customer photo quality & MediaPipe pose before TryOnCloud generation",
)
async def validate_customer_photo(
    product_id: int = Form(...),
    person_image: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id, Product.is_active == True)
        .first()
    )
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Product not found.")

    elig = evaluate_clothing_eligibility(product)
    if not elig.eligible or not elig.garment_type:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=elig.reason)

    raw_bytes = await person_image.read()
    report, _ = TryOnPhotoValidator.validate_and_sanitize(
        raw_bytes=raw_bytes,
        garment_type=elig.garment_type,
    )
    return PhotoValidationResponse(**report.to_dict())


@router.post(
    "/generate",
    response_model=TryOnSessionResponse,
    summary="Generate Virtual Try-On image via TryOnCloud API + Outfit Analysis & Recommendations",
)
async def generate_virtual_tryon(
    product_id: int = Form(...),
    consent: bool = Form(...),
    person_image: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    # Opportunistic expiry cleanup
    tryon_storage.cleanup_expired_sessions(db)

    if not consent:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Explicit customer consent is required before uploading or processing your photograph.",
        )

    product = (
        db.query(Product)
        .options(joinedload(Product.category))
        .filter(Product.id == product_id, Product.is_active == True)
        .first()
    )
    if not product:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Product #{product_id} not found or unavailable.",
        )

    # 1. Enforce strict clothing-only eligibility
    elig = evaluate_clothing_eligibility(product)
    if not elig.eligible or not elig.garment_type:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=elig.reason)

    # 2. Enforce per-user hourly rate limit
    allowed, used, limit = tryon_storage.check_rate_limit(db, current_user.id)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Virtual Try-On rate limit reached ({used}/{limit} per hour). Please wait before generating again.",
        )

    # 3. Read and CV-validate uploaded photo (Pillow + OpenCV + MediaPipe)
    raw_bytes = await person_image.read()
    report, sanitized_person_bytes = TryOnPhotoValidator.validate_and_sanitize(
        raw_bytes=raw_bytes,
        garment_type=elig.garment_type,
    )
    if not report.valid or not sanitized_person_bytes:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="; ".join(report.errors) or "Uploaded photo did not pass quality validation.",
        )

    # 4. Call TryOnCloud API (or explicit mock mode)
    try:
        generated_png_bytes, is_mock = tryoncloud_client.generate_tryon(
            person_image_bytes=sanitized_person_bytes,
            garment_image_url=product.image_url,
        )
    except TryOnCloudError as exc:
        raise HTTPException(status_code=exc.status_code, detail=exc.message)

    # 5. Persist images privately (outside public /uploads) with 24h auto-expiry
    tryon_uuid = str(uuid.uuid4())
    now = datetime.now(timezone.utc)
    expires_at = now + timedelta(hours=settings.TRYON_RETENTION_HOURS)

    person_rel, gen_rel = tryon_storage.save_session_images(
        user_id=current_user.id,
        tryon_uuid=tryon_uuid,
        person_bytes=sanitized_person_bytes,
        generated_bytes=generated_png_bytes,
    )

    # 6. Personalized Multimodal Outfit Analysis (appearance, proportions, skin tone, fit & styling)
    analysis_dict = tryon_analysis_service.analyze_generated_outfit(
        generated_png_bytes=generated_png_bytes,
        garment_name=product.name,
        garment_type=elig.garment_type,
        is_mock=is_mock,
        person_png_bytes=sanitized_person_bytes,
    )

    # 7. Real DB Complete-the-Look (6 unique buckets) & non-overlapping Complementary Clothing
    complete_buckets_raw = tryon_analysis_service.get_complete_look_recommendations(
        db=db,
        product=product,
        garment_type=elig.garment_type,
        limit_per_bucket=4,
    )
    complete_look_payload = CompleteLookBuckets(
        pants=[_to_recommended_item(c) for c in complete_buckets_raw["pants"]],
        shoes=[_to_recommended_item(c) for c in complete_buckets_raw["shoes"]],
        watches=[_to_recommended_item(c) for c in complete_buckets_raw["watches"]],
        jewellery=[_to_recommended_item(c) for c in complete_buckets_raw["jewellery"]],
        bags=[_to_recommended_item(c) for c in complete_buckets_raw["bags"]],
        accessories=[_to_recommended_item(c) for c in complete_buckets_raw["accessories"]],
    )

    look_excluded_ids = {
        c.product.id
        for bucket_items in complete_buckets_raw.values()
        for c in bucket_items
    }
    look_excluded_titles = {
        " ".join((c.product.name or "").strip().lower().split())
        for bucket_items in complete_buckets_raw.values()
        for c in bucket_items
    }
    comp_items = tryon_analysis_service.get_complementary_clothing(
        db=db,
        product=product,
        garment_type=elig.garment_type,
        limit=4,
        exclude_ids=look_excluded_ids,
        exclude_titles=look_excluded_titles,
    )

    session_row = VirtualTryOnSession(
        tryon_uuid=tryon_uuid,
        user_id=current_user.id,
        product_id=product.id,
        garment_type=elig.garment_type,
        consent_given=True,
        consent_timestamp=now,
        person_image_path=person_rel,
        generated_image_path=gen_rel,
        validation_report=report.to_dict(),
        outfit_analysis=analysis_dict,
        status="COMPLETED",
        is_mock=is_mock,
        expires_at=expires_at,
        created_at=now,
    )
    db.add(session_row)
    db.commit()
    db.refresh(session_row)

    remaining = max(0, limit - (used + 1))

    return TryOnSessionResponse(
        tryon_uuid=tryon_uuid,
        product_id=product.id,
        product_name=product.name,
        garment_type=elig.garment_type,
        status=session_row.status,
        is_mock=is_mock,
        person_image_endpoint=f"{settings.API_V1_STR}/tryon/sessions/{tryon_uuid}/image/person",
        generated_image_endpoint=f"{settings.API_V1_STR}/tryon/sessions/{tryon_uuid}/image/generated",
        validation_report=PhotoValidationResponse(**report.to_dict()),
        outfit_analysis=OutfitAnalysisPayload(**analysis_dict),
        complementary_products=[_to_recommended_item(c) for c in comp_items],
        complete_the_look=complete_look_payload,
        rate_limit_remaining=remaining,
        expires_at=expires_at,
        created_at=now,
    )


@router.get(
    "/sessions",
    response_model=List[TryOnSessionResponse],
    summary="List authenticated user's active try-on sessions",
)
def list_my_tryon_sessions(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    tryon_storage.cleanup_expired_sessions(db)
    now = datetime.now(timezone.utc)
    rows = (
        db.query(VirtualTryOnSession)
        .options(joinedload(VirtualTryOnSession.product))
        .filter(
            VirtualTryOnSession.user_id == current_user.id,
            VirtualTryOnSession.expires_at > now,
        )
        .order_by(VirtualTryOnSession.created_at.desc())
        .limit(10)
        .all()
    )
    results: List[TryOnSessionResponse] = []
    for row in rows:
        results.append(
            TryOnSessionResponse(
                tryon_uuid=row.tryon_uuid,
                product_id=row.product_id,
                product_name=row.product.name if row.product else "Garment",
                garment_type=row.garment_type,
                status=row.status,
                is_mock=row.is_mock,
                person_image_endpoint=f"{settings.API_V1_STR}/tryon/sessions/{row.tryon_uuid}/image/person",
                generated_image_endpoint=f"{settings.API_V1_STR}/tryon/sessions/{row.tryon_uuid}/image/generated"
                if row.generated_image_path
                else None,
                validation_report=PhotoValidationResponse(**(row.validation_report or {})),
                outfit_analysis=OutfitAnalysisPayload(**(row.outfit_analysis or {"analysis_available": False})),
                complementary_products=[],
                rate_limit_remaining=0,
                expires_at=row.expires_at,
                created_at=row.created_at,
            )
        )
    return results


@router.get(
    "/sessions/{tryon_uuid}/image/{kind}",
    summary="Securely download or view private person/generated try-on PNG (owner only)",
)
def get_private_tryon_image(
    tryon_uuid: str,
    kind: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    if kind not in ("person", "generated"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Image kind must be 'person' or 'generated'.")

    session_row = (
        db.query(VirtualTryOnSession)
        .filter(VirtualTryOnSession.tryon_uuid == tryon_uuid)
        .first()
    )
    if not session_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Try-On session not found.")

    if session_row.user_id != current_user.id and not current_user.is_administrator:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied to private try-on image.")

    rel_path = session_row.person_image_path if kind == "person" else session_row.generated_image_path
    if not rel_path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Requested image not available.")

    try:
        img_bytes = tryon_storage.read_private_image(rel_path)
    except FileNotFoundError:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image has expired or been deleted.")

    return Response(
        content=img_bytes,
        media_type="image/png",
        headers={
            "Cache-Control": "private, no-store, max-age=0",
            "Content-Disposition": f'inline; filename="cloudcart-tryon-{kind}-{tryon_uuid[:8]}.png"',
        },
    )


@router.delete(
    "/sessions/{tryon_uuid}",
    summary="Immediately delete private try-on photos and session record",
)
def delete_tryon_session(
    tryon_uuid: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    session_row = (
        db.query(VirtualTryOnSession)
        .filter(VirtualTryOnSession.tryon_uuid == tryon_uuid)
        .first()
    )
    if not session_row:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Try-On session not found.")

    if session_row.user_id != current_user.id and not current_user.is_administrator:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Access denied.")

    tryon_storage.delete_session_files(session_row)
    db.delete(session_row)
    db.commit()
    return {"message": "Try-On photos and session permanently deleted.", "tryon_uuid": tryon_uuid}
