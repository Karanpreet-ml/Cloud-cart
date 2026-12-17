"""
CloudCart AI Virtual Try-On Module.
Includes garment eligibility classifier, OpenCV/Pillow/MediaPipe photo validator,
TryOnCloud API client, private storage + rate limiter, and outfit analysis services.
"""
from app.tryon.garment_classifier import evaluate_clothing_eligibility, GarmentEligibility
from app.tryon.image_validator import TryOnPhotoValidator, PhotoValidationReport
from app.tryon.tryoncloud_client import tryoncloud_client, TryOnCloudError
from app.tryon.storage_service import tryon_storage
from app.tryon.analysis_service import tryon_analysis_service

__all__ = [
    "evaluate_clothing_eligibility",
    "GarmentEligibility",
    "TryOnPhotoValidator",
    "PhotoValidationReport",
    "tryoncloud_client",
    "TryOnCloudError",
    "tryon_storage",
    "tryon_analysis_service",
]
