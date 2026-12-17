from datetime import datetime
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.schemas.recommendation import RecommendedProductItem


class TryOnEligibilityResponse(BaseModel):
    product_id: int
    eligible: bool
    garment_type: Optional[str] = None
    garment_label: Optional[str] = None
    photo_requirements: List[str] = []
    reason: str
    mock_mode: bool = False


class PhotoValidationResponse(BaseModel):
    valid: bool
    width: int
    height: int
    format: str
    file_size_bytes: int
    brightness: float
    blur_score: float
    person_detected: bool
    pose_confidence: float
    framing_detected: str
    errors: List[str] = []
    warnings: List[str] = []


class OutfitColorItem(BaseModel):
    name: str
    hex: Optional[str] = None
    why: Optional[str] = None


class AppearanceProfilePayload(BaseModel):
    skin_tone: Optional[str] = None
    undertone: Optional[str] = None
    style_presentation: Optional[str] = None
    body_proportions: Optional[str] = None
    clothing_fit: Optional[str] = None


class CompleteLookGuidance(BaseModel):
    pants: Optional[str] = None
    shoes: Optional[str] = None
    watches: Optional[str] = None
    jewellery: Optional[str] = None
    bags: Optional[str] = None
    accessories: Optional[str] = None


class CompleteLookBuckets(BaseModel):
    pants: List[RecommendedProductItem] = []
    shoes: List[RecommendedProductItem] = []
    watches: List[RecommendedProductItem] = []
    jewellery: List[RecommendedProductItem] = []
    bags: List[RecommendedProductItem] = []
    accessories: List[RecommendedProductItem] = []


class OutfitAnalysisPayload(BaseModel):
    analysis_available: bool = False
    model_used: Optional[str] = None
    reason: Optional[str] = None
    outfit_description: Optional[str] = None
    appearance_profile: Optional[AppearanceProfilePayload] = None
    visible_colors: List[OutfitColorItem] = []
    recommended_green_shades: List[OutfitColorItem] = []
    recommended_colors: List[OutfitColorItem] = []
    recommended_styles_and_designs: List[str] = []
    styling_suggestions: List[str] = []
    complete_look_guidance: Optional[CompleteLookGuidance] = None


class TryOnSessionResponse(BaseModel):
    tryon_uuid: str
    product_id: int
    product_name: str
    garment_type: str
    status: str
    is_mock: bool
    person_image_endpoint: str
    generated_image_endpoint: Optional[str] = None
    validation_report: PhotoValidationResponse
    outfit_analysis: OutfitAnalysisPayload
    complementary_products: List[RecommendedProductItem] = []
    complete_the_look: CompleteLookBuckets = Field(default_factory=CompleteLookBuckets)
    rate_limit_remaining: int = 0
    expires_at: datetime
    created_at: datetime
