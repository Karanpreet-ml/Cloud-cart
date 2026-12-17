"""
CloudCart AI Smart Product Recommendation Module.
Provides Scikit-learn TF-IDF content similarity, collaborative co-purchase filtering,
and privacy-preserving user interaction tracking.
"""
from app.recommendation.tfidf_engine import tfidf_engine, ScoredProduct
from app.recommendation.collaborative_engine import collaborative_engine
from app.recommendation.interaction_service import interaction_service
from app.recommendation.service import recommendation_service

__all__ = [
    "tfidf_engine",
    "ScoredProduct",
    "collaborative_engine",
    "interaction_service",
    "recommendation_service",
]
