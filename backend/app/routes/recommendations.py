from typing import List, Optional
from fastapi import APIRouter, Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.session import get_db
from app.models.token import RevokedToken
from app.models.user import User
from app.recommendation.interaction_service import interaction_service
from app.recommendation.service import recommendation_service
from app.recommendation.tfidf_engine import ScoredProduct
from app.routes.deps import get_current_active_user, oauth2_scheme
from app.schemas.recommendation import (
    BasedOnInterestsResponse,
    BrowsingHistoryItem,
    InteractionTrackRequest,
    InteractionTrackResponse,
    PreferredCategoryItem,
    RecommendedProductItem,
)

router = APIRouter(prefix="/recommendations", tags=["AI Recommendations"])


def get_optional_current_user(
    token: Optional[str] = Depends(oauth2_scheme),
    db: Session = Depends(get_db),
) -> Optional[User]:
    """
    Safely extracts the authenticated user if a valid access token is provided,
    or returns None for anonymous visitors. Never leaks or assumes another user's identity.
    """
    if not token:
        return None
    payload = decode_token(token)
    if not payload or payload.get("type") != "access":
        return None

    jti = payload.get("jti")
    if jti:
        is_revoked = db.query(RevokedToken).filter(RevokedToken.jti == jti).first()
        if is_revoked:
            return None

    user_id = payload.get("sub")
    if not user_id:
        return None
    try:
        user = db.query(User).filter(User.id == int(user_id), User.is_active == True).first()
        return user
    except (ValueError, TypeError):
        return None


def _to_recommended_item(scored: ScoredProduct) -> RecommendedProductItem:
    p = scored.product
    return RecommendedProductItem(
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
        category_name=p.category.name if p.category else None,
        category_slug=p.category.slug if p.category else None,
        store_name=p.store_name,
        rating=p.rating,
        reviews_count=p.reviews_count,
        is_featured=p.is_featured,
        is_active=p.is_active,
        score=scored.score,
        reason=scored.reason,
        recommendation_type=scored.recommendation_type,
    )


@router.post(
    "/track",
    response_model=InteractionTrackResponse,
    summary="Track product interaction (view, click, cart addition)",
)
def track_interaction(
    payload: InteractionTrackRequest,
    x_session_id: Optional[str] = Header(None, alias="X-Session-Id"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """
    Records customer interaction events (VIEW, CLICK, CART_ADD) for either
    an authenticated user or an anonymous visitor identified by session_id.
    """
    effective_session = payload.session_id or x_session_id
    if not current_user and not effective_session:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either authentication or X-Session-Id is required to track interactions.",
        )

    try:
        interaction = interaction_service.record_interaction(
            db=db,
            product_id=payload.product_id,
            interaction_type=payload.interaction_type,
            user_id=current_user.id if current_user else None,
            session_id=effective_session,
        )
    except ValueError as ve:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(ve))

    if not interaction:
        return InteractionTrackResponse(
            status="ignored",
            interaction_id=None,
            interaction_type=payload.interaction_type.upper(),
            product_id=payload.product_id,
        )

    return InteractionTrackResponse(
        status="recorded",
        interaction_id=interaction.id,
        interaction_type=interaction.interaction_type,
        product_id=interaction.product_id,
    )


@router.get(
    "/similar/{product_id}",
    response_model=List[RecommendedProductItem],
    summary="Get TF-IDF & Cosine Similarity similar products",
)
def get_similar_products(
    product_id: int,
    limit: int = Query(8, ge=1, le=24),
    db: Session = Depends(get_db),
):
    """Returns products similar to `product_id` based on names, descriptions, brands, keywords, and categories."""
    items = recommendation_service.get_similar_products(db=db, product_id=product_id, limit=limit)
    return [_to_recommended_item(i) for i in items]


@router.get(
    "/frequently-bought-together/{product_id}",
    response_model=List[RecommendedProductItem],
    summary="Get Frequently Bought Together recommendations",
)
def get_frequently_bought_together(
    product_id: int,
    limit: int = Query(6, ge=1, le=12),
    db: Session = Depends(get_db),
):
    """Returns products commonly purchased together with `product_id` from real order co-occurrence."""
    items = recommendation_service.get_frequently_bought_together(
        db=db, product_id=product_id, limit=limit
    )
    return [_to_recommended_item(i) for i in items]


@router.get(
    "/for-you",
    response_model=List[RecommendedProductItem],
    summary="Get personalized Recommended For You products",
)
def get_recommended_for_you(
    limit: int = Query(12, ge=1, le=24),
    session_id: Optional[str] = Query(None),
    x_session_id: Optional[str] = Header(None, alias="X-Session-Id"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """
    Personalized recommendations combining browsing history, preferred categories,
    and purchase exclusions for the requesting user or anonymous session.
    """
    effective_session = session_id or x_session_id
    items = recommendation_service.get_recommended_for_you(
        db=db,
        user_id=current_user.id if current_user else None,
        session_id=effective_session,
        limit=limit,
    )
    return [_to_recommended_item(i) for i in items]


@router.get(
    "/based-on-interests",
    response_model=BasedOnInterestsResponse,
    summary="Get preferred categories and interest-based recommendations",
)
def get_based_on_interests(
    limit: int = Query(10, ge=1, le=24),
    session_id: Optional[str] = Query(None),
    x_session_id: Optional[str] = Header(None, alias="X-Session-Id"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """Identifies preferred categories from browsing, cart, and purchase activity and recommends matching items."""
    effective_session = session_id or x_session_id
    pref_cats, recs = recommendation_service.get_based_on_interests(
        db=db,
        user_id=current_user.id if current_user else None,
        session_id=effective_session,
        limit=limit,
    )
    return BasedOnInterestsResponse(
        preferred_categories=[
            PreferredCategoryItem(
                id=cat.id,
                name=cat.name,
                slug=cat.slug,
                preference_score=round(score, 2),
            )
            for cat, score in pref_cats
        ],
        recommendations=[_to_recommended_item(r) for r in recs],
    )


@router.get(
    "/browsing-history",
    response_model=List[BrowsingHistoryItem],
    summary="Get recently viewed products for current user or session",
)
def get_browsing_history(
    limit: int = Query(12, ge=1, le=30),
    session_id: Optional[str] = Query(None),
    x_session_id: Optional[str] = Header(None, alias="X-Session-Id"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_optional_current_user),
):
    """
    Returns recently viewed products strictly scoped to the requesting user or session ID.
    Never exposes another customer's browsing history.
    """
    effective_session = session_id or x_session_id
    if not current_user and not effective_session:
        return []

    history = recommendation_service.get_browsing_history(
        db=db,
        user_id=current_user.id if current_user else None,
        session_id=effective_session,
        limit=limit,
    )
    return [
        BrowsingHistoryItem(
            id=p.id,
            name=p.name,
            slug=p.slug,
            price=p.price,
            original_price=p.original_price,
            brand=p.brand,
            stock=p.stock,
            image_url=p.image_url,
            category_id=p.category_id,
            category_name=p.category.name if p.category else None,
            category_slug=p.category.slug if p.category else None,
            rating=p.rating,
            viewed_at=ts,
        )
        for p, ts in history
    ]


@router.get(
    "/purchase-based",
    response_model=List[RecommendedProductItem],
    summary="Get purchase-based recommendations (Authenticated users only)",
)
def get_purchase_based_recommendations(
    limit: int = Query(10, ge=1, le=24),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """
    Strictly authenticated endpoint: recommends products based on the customer's
    previous purchases and frequently co-purchased combinations, excluding already-purchased items.
    """
    items = recommendation_service.get_purchase_based_recommendations(
        db=db, user_id=current_user.id, limit=limit
    )
    return [_to_recommended_item(i) for i in items]
