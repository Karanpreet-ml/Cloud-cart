"""
Unified Recommendation Orchestration Service.
Combines TF-IDF content similarity, preferred categories, browsing history,
and collaborative order co-occurrence while enforcing stock availability and
excluding already-purchased items when appropriate.
"""
from typing import Dict, List, Optional, Set, Tuple
from datetime import datetime
from sqlalchemy.orm import Session, joinedload

from app.models.category import Category
from app.models.product import Product
from app.recommendation.tfidf_engine import ScoredProduct, tfidf_engine
from app.recommendation.collaborative_engine import collaborative_engine
from app.recommendation.interaction_service import interaction_service


class RecommendationService:
    """High-level orchestration for all 5 CloudCart AI recommendation capabilities."""

    @staticmethod
    def get_similar_products(
        db: Session,
        product_id: int,
        limit: int = 8,
    ) -> List[ScoredProduct]:
        return tfidf_engine.get_similar_products(db=db, product_id=product_id, limit=limit)

    @staticmethod
    def get_frequently_bought_together(
        db: Session,
        product_id: int,
        limit: int = 6,
    ) -> List[ScoredProduct]:
        return collaborative_engine.get_frequently_bought_together(
            db=db, product_id=product_id, limit=limit
        )

    @staticmethod
    def get_recommended_for_you(
        db: Session,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
        limit: int = 12,
    ) -> List[ScoredProduct]:
        """
        Generates personalized 'Recommended For You' products using:
        - User browsing, click, cart, and purchase signals (TF-IDF profile).
        - Preferred category scores.
        - Cold-start fallback to top-rated in-stock active products if no history exists.
        Excludes unavailable items and already-purchased items.
        """
        purchased_ids = interaction_service.get_purchased_product_ids(db, user_id)
        seed_weights = interaction_service.get_interaction_seed_weights(
            db=db, user_id=user_id, session_id=session_id
        )
        pref_cats = interaction_service.get_preferred_categories(
            db=db, user_id=user_id, session_id=session_id, limit=6
        )
        cat_scores: Dict[int, float] = {cat.id: score for cat, score in pref_cats}

        if seed_weights or cat_scores:
            recs = tfidf_engine.get_profile_recommendations(
                db=db,
                seed_weights=seed_weights,
                preferred_category_scores=cat_scores,
                exclude_ids=purchased_ids,
                limit=limit,
                recommendation_type="RECOMMENDED_FOR_YOU",
            )
            if recs:
                return recs

        # Cold-start fallback: top-rated active in-stock products from real DB (deduplicated)
        query = (
            db.query(Product)
            .options(joinedload(Product.category))
            .filter(Product.is_active == True, Product.stock > 0)
        )
        if purchased_ids:
            query = query.filter(~Product.id.in_(purchased_ids))

        top_products = (
            query.order_by(
                Product.is_featured.desc(),
                Product.rating.desc(),
                Product.reviews_count.desc(),
                Product.id.desc(),
            )
            .limit(limit * 3)
            .all()
        )
        deduped: List[ScoredProduct] = []
        seen_ids: Set[int] = set()
        seen_names: Set[str] = set()
        for p in top_products:
            nkey = tfidf_engine._normalize_title_key(p.name)
            if p.id in seen_ids or (nkey and nkey in seen_names):
                continue
            seen_ids.add(p.id)
            if nkey:
                seen_names.add(nkey)
            deduped.append(
                ScoredProduct(
                    product=p,
                    score=round(min(float(p.rating or 4.5) / 5.0, 1.0), 4),
                    reason="Popular top-rated pick in store",
                    recommendation_type="POPULAR_FALLBACK",
                )
            )
            if len(deduped) >= limit:
                break
        return deduped

    @staticmethod
    def get_based_on_interests(
        db: Session,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
        limit: int = 10,
    ) -> Tuple[List[Tuple[Category, float]], List[ScoredProduct]]:
        """
        Returns (preferred_categories_list, recommended_products_list)
        strictly derived from the user's browsing, cart, and purchase category affinities.
        """
        preferred_cats = interaction_service.get_preferred_categories(
            db=db, user_id=user_id, session_id=session_id, limit=5
        )
        purchased_ids = interaction_service.get_purchased_product_ids(db, user_id)
        seed_weights = interaction_service.get_interaction_seed_weights(
            db=db, user_id=user_id, session_id=session_id
        )
        cat_scores: Dict[int, float] = {cat.id: score for cat, score in preferred_cats}

        if not preferred_cats and not seed_weights:
            # Diverse cold-start items (offset past the top Recommended-For-You slice to avoid identical cards)
            pool = RecommendationService.get_recommended_for_you(
                db=db, user_id=user_id, session_id=session_id, limit=limit * 2
            )
            return [], pool[limit: limit * 2] if len(pool) > limit else pool

        recs = tfidf_engine.get_profile_recommendations(
            db=db,
            seed_weights=seed_weights,
            preferred_category_scores=cat_scores,
            exclude_ids=purchased_ids,
            limit=limit,
            recommendation_type="BASED_ON_INTERESTS",
        )
        return preferred_cats, recs

    @staticmethod
    def get_purchase_based_recommendations(
        db: Session,
        user_id: int,
        limit: int = 10,
    ) -> List[ScoredProduct]:
        return collaborative_engine.get_purchase_based_recommendations(
            db=db, user_id=user_id, limit=limit
        )

    @staticmethod
    def get_browsing_history(
        db: Session,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
        limit: int = 12,
    ) -> List[Tuple[Product, datetime]]:
        return interaction_service.get_browsing_history(
            db=db, user_id=user_id, session_id=session_id, limit=limit
        )


recommendation_service = RecommendationService()
