from datetime import datetime
from decimal import Decimal
from typing import List, Optional
from pydantic import BaseModel, ConfigDict, Field


class InteractionTrackRequest(BaseModel):
    product_id: int = Field(..., gt=0, description="Interacted product ID")
    interaction_type: str = Field(..., description="VIEW, CLICK, CART_ADD, or PURCHASE")
    session_id: Optional[str] = Field(None, max_length=100, description="Anonymous visitor session ID")


class InteractionTrackResponse(BaseModel):
    status: str
    interaction_id: Optional[int] = None
    interaction_type: str
    product_id: int


class RecommendedProductItem(BaseModel):
    id: int
    name: str
    slug: str
    description: Optional[str] = None
    price: Decimal
    original_price: Optional[Decimal] = None
    brand: Optional[str] = None
    badge: Optional[str] = None
    stock: int
    image_url: Optional[str] = None
    category_id: int
    category_name: Optional[str] = None
    category_slug: Optional[str] = None
    store_name: Optional[str] = None
    rating: Decimal = Decimal("4.50")
    reviews_count: int = 0
    is_featured: bool = False
    is_active: bool = True
    # Recommendation metadata
    score: float = Field(0.0, ge=0.0, le=1.0)
    reason: str
    recommendation_type: str

    model_config = ConfigDict(from_attributes=True)


class PreferredCategoryItem(BaseModel):
    id: int
    name: str
    slug: str
    preference_score: float


class BasedOnInterestsResponse(BaseModel):
    preferred_categories: List[PreferredCategoryItem]
    recommendations: List[RecommendedProductItem]


class BrowsingHistoryItem(BaseModel):
    id: int
    name: str
    slug: str
    price: Decimal
    original_price: Optional[Decimal] = None
    brand: Optional[str] = None
    stock: int
    image_url: Optional[str] = None
    category_id: int
    category_name: Optional[str] = None
    category_slug: Optional[str] = None
    rating: Decimal = Decimal("4.50")
    viewed_at: datetime
