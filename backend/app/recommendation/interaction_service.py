"""
Customer Interaction & Category Preference Tracking Service.
Records views, clicks, cart additions, and purchases in PostgreSQL for both
authenticated users and anonymous session IDs, while enforcing strict user privacy.
"""
import logging
from datetime import datetime, timedelta, timezone
from typing import Dict, List, Optional, Set, Tuple

from sqlalchemy import desc
from sqlalchemy.orm import Session, joinedload

from app.models.category import Category
from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.recommendation import (
    InteractionType,
    UserCategoryPreference,
    UserInteraction,
)

logger = logging.getLogger("cloudcart.recommendation.interactions")


class InteractionTrackingService:
    """Manages recording and querying user product interactions and category preferences."""

    DEDUP_WINDOW_SECONDS = 30

    @classmethod
    def record_interaction(
        cls,
        db: Session,
        product_id: int,
        interaction_type: str,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
    ) -> Optional[UserInteraction]:
        """
        Records a user or anonymous session interaction with an active product
        and increments category preference affinity.
        """
        if not user_id and not session_id:
            return None

        itype = interaction_type.upper().strip()
        if itype not in InteractionType.WEIGHTS:
            raise ValueError(f"Unsupported interaction type: {interaction_type}")

        product = db.query(Product).filter(Product.id == product_id).first()
        if not product or not product.is_active:
            return None

        now = datetime.now(timezone.utc)

        # Deduplicate rapid VIEW / CLICK events within 30 seconds
        if itype in (InteractionType.VIEW, InteractionType.CLICK):
            cutoff = now - timedelta(seconds=cls.DEDUP_WINDOW_SECONDS)
            dup_query = db.query(UserInteraction).filter(
                UserInteraction.product_id == product_id,
                UserInteraction.interaction_type == itype,
                UserInteraction.created_at >= cutoff,
            )
            if user_id:
                dup_query = dup_query.filter(UserInteraction.user_id == user_id)
            else:
                dup_query = dup_query.filter(UserInteraction.session_id == session_id)

            existing_recent = dup_query.first()
            if existing_recent:
                return existing_recent

        weight = InteractionType.WEIGHTS[itype]
        interaction = UserInteraction(
            user_id=user_id,
            session_id=session_id if not user_id else None,
            product_id=product.id,
            category_id=product.category_id,
            interaction_type=itype,
            weight=weight,
            created_at=now,
        )
        db.add(interaction)

        # Update category preference score
        if product.category_id:
            cls._increment_category_preference(
                db=db,
                category_id=product.category_id,
                delta=weight,
                user_id=user_id,
                session_id=session_id if not user_id else None,
                now=now,
            )

        try:
            db.commit()
            db.refresh(interaction)
        except Exception as exc:
            db.rollback()
            logger.warning(f"Failed to persist interaction: {exc}")
            return None

        return interaction

    @staticmethod
    def _increment_category_preference(
        db: Session,
        category_id: int,
        delta: float,
        user_id: Optional[int],
        session_id: Optional[str],
        now: datetime,
    ) -> None:
        if user_id:
            pref = (
                db.query(UserCategoryPreference)
                .filter(
                    UserCategoryPreference.user_id == user_id,
                    UserCategoryPreference.category_id == category_id,
                )
                .first()
            )
        elif session_id:
            pref = (
                db.query(UserCategoryPreference)
                .filter(
                    UserCategoryPreference.session_id == session_id,
                    UserCategoryPreference.category_id == category_id,
                )
                .first()
            )
        else:
            return

        if pref:
            pref.preference_score = round(float(pref.preference_score) + delta, 2)
            pref.updated_at = now
        else:
            pref = UserCategoryPreference(
                user_id=user_id,
                session_id=session_id if not user_id else None,
                category_id=category_id,
                preference_score=delta,
                updated_at=now,
            )
            db.add(pref)

    @staticmethod
    def get_browsing_history(
        db: Session,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
        limit: int = 12,
    ) -> List[Tuple[Product, datetime]]:
        """
        Returns distinct recently viewed or clicked active products strictly scoped
        to the requesting user_id or session_id.
        """
        if not user_id and not session_id:
            return []

        query = (
            db.query(UserInteraction)
            .options(joinedload(UserInteraction.product).joinedload(Product.category))
            .filter(
                UserInteraction.interaction_type.in_(
                    [InteractionType.VIEW, InteractionType.CLICK]
                )
            )
        )
        if user_id:
            if session_id:
                query = query.filter(
                    (UserInteraction.user_id == user_id)
                    | (UserInteraction.session_id == session_id)
                )
            else:
                query = query.filter(UserInteraction.user_id == user_id)
        else:
            query = query.filter(UserInteraction.session_id == session_id)

        rows = (
            query.order_by(desc(UserInteraction.created_at))
            .limit(limit * 4)
            .all()
        )

        seen_pids: Set[int] = set()
        history: List[Tuple[Product, datetime]] = []
        for row in rows:
            if not row.product or not row.product.is_active:
                continue
            if row.product_id in seen_pids:
                continue
            seen_pids.add(row.product_id)
            history.append((row.product, row.created_at))
            if len(history) >= limit:
                break

        return history

    @staticmethod
    def get_preferred_categories(
        db: Session,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
        limit: int = 5,
    ) -> List[Tuple[Category, float]]:
        """
        Returns top preferred categories ordered by accumulated interaction score.
        """
        if not user_id and not session_id:
            return []

        query = db.query(UserCategoryPreference).options(
            joinedload(UserCategoryPreference.category)
        )
        if user_id:
            if session_id:
                query = query.filter(
                    (UserCategoryPreference.user_id == user_id)
                    | (UserCategoryPreference.session_id == session_id)
                )
            else:
                query = query.filter(UserCategoryPreference.user_id == user_id)
        else:
            query = query.filter(UserCategoryPreference.session_id == session_id)

        rows = (
            query.order_by(desc(UserCategoryPreference.preference_score))
            .limit(limit * 2)
            .all()
        )

        merged: Dict[int, Tuple[Category, float]] = {}
        for row in rows:
            if not row.category or not row.category.is_active:
                continue
            if row.category_id in merged:
                existing_cat, existing_score = merged[row.category_id]
                merged[row.category_id] = (existing_cat, existing_score + float(row.preference_score))
            else:
                merged[row.category_id] = (row.category, float(row.preference_score))

        sorted_cats = sorted(merged.values(), key=lambda x: x[1], reverse=True)
        return sorted_cats[:limit]

    @staticmethod
    def get_interaction_seed_weights(
        db: Session,
        user_id: Optional[int] = None,
        session_id: Optional[str] = None,
        limit: int = 40,
    ) -> Dict[int, float]:
        """Aggregates weighted product interaction signals for TF-IDF profile generation."""
        if not user_id and not session_id:
            return {}

        query = db.query(UserInteraction)
        if user_id:
            if session_id:
                query = query.filter(
                    (UserInteraction.user_id == user_id)
                    | (UserInteraction.session_id == session_id)
                )
            else:
                query = query.filter(UserInteraction.user_id == user_id)
        else:
            query = query.filter(UserInteraction.session_id == session_id)

        rows = query.order_by(desc(UserInteraction.created_at)).limit(limit).all()

        weights: Dict[int, float] = {}
        for idx, row in enumerate(rows):
            # Recency decay: recent interactions carry slightly higher weight
            recency_factor = max(0.4, 1.0 - (idx * 0.015))
            weights[row.product_id] = weights.get(row.product_id, 0.0) + (
                float(row.weight) * recency_factor
            )
        return weights

    @staticmethod
    def get_purchased_product_ids(db: Session, user_id: Optional[int]) -> Set[int]:
        """Returns product IDs already purchased by the authenticated user."""
        if not user_id:
            return set()
        rows = (
            db.query(OrderItem.product_id)
            .join(Order, Order.id == OrderItem.order_id)
            .filter(Order.user_id == user_id, Order.status != "CANCELLED")
            .distinct()
            .all()
        )
        return {int(r[0]) for r in rows}


interaction_service = InteractionTrackingService()
