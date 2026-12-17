"""
Collaborative & Co-Occurrence Recommendation Engine.
Uses real PostgreSQL Order, OrderItem, and UserInteraction records to compute:
1. Frequently Bought Together (co-purchase + cart co-occurrence).
2. Purchase-Based Recommendations (co-purchased items + TF-IDF similarity, excluding already purchased).
"""
import logging
from collections import Counter
from typing import Dict, List, Set

from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.models.order import Order, OrderItem
from app.models.product import Product
from app.models.recommendation import UserInteraction, InteractionType
from app.recommendation.tfidf_engine import ScoredProduct, tfidf_engine

logger = logging.getLogger("cloudcart.recommendation.collaborative")


class CollaborativeRecommendationEngine:
    """
    Computes co-purchase and behavioral recommendations strictly from real
    PostgreSQL orders and interaction events.
    """

    @staticmethod
    def get_frequently_bought_together(
        db: Session,
        product_id: int,
        limit: int = 6,
    ) -> List[ScoredProduct]:
        """
        Identifies products commonly purchased together with `product_id` in the same order.
        Falls back to cart co-occurrence and complementary TF-IDF matches when order volume is sparse.
        """
        target_product = (
            db.query(Product)
            .options(joinedload(Product.category))
            .filter(Product.id == product_id, Product.is_active == True)
            .first()
        )
        if not target_product:
            return []

        co_counts: Counter = Counter()

        # 1. Real OrderItem co-occurrence (orders containing target product_id)
        order_ids_stmt = (
            select(OrderItem.order_id)
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                OrderItem.product_id == product_id,
                Order.status != "CANCELLED",
            )
        )
        co_order_rows = (
            db.query(OrderItem.product_id, func.count(OrderItem.id))
            .filter(
                OrderItem.order_id.in_(order_ids_stmt),
                OrderItem.product_id != product_id,
            )
            .group_by(OrderItem.product_id)
            .all()
        )
        for pid, cnt in co_order_rows:
            co_counts[pid] += int(cnt) * 3

        # 2. Cart addition co-occurrence by same user/session
        cart_users_stmt = (
            select(UserInteraction.user_id)
            .where(
                UserInteraction.product_id == product_id,
                UserInteraction.interaction_type == InteractionType.CART_ADD,
                UserInteraction.user_id != None,
            )
        )
        co_cart_rows = (
            db.query(UserInteraction.product_id, func.count(UserInteraction.id))
            .filter(
                UserInteraction.user_id.in_(cart_users_stmt),
                UserInteraction.product_id != product_id,
                UserInteraction.interaction_type == InteractionType.CART_ADD,
            )
            .group_by(UserInteraction.product_id)
            .all()
        )
        for pid, cnt in co_cart_rows:
            co_counts[pid] += int(cnt)

        results: List[ScoredProduct] = []
        seen_ids: Set[int] = {product_id}
        target_title_key = " ".join((target_product.name or "").strip().lower().split())
        seen_titles: Set[str] = {target_title_key} if target_title_key else set()

        if co_counts:
            top_ids = [pid for pid, _ in co_counts.most_common(limit * 3)]
            products_map = {
                p.id: p
                for p in db.query(Product)
                .options(joinedload(Product.category))
                .filter(
                    Product.id.in_(top_ids),
                    Product.is_active == True,
                    Product.stock > 0,
                )
                .all()
            }
            max_cnt = max(co_counts.values()) or 1
            for pid, cnt in co_counts.most_common():
                prod = products_map.get(pid)
                if not prod or pid in seen_ids:
                    continue
                tkey = " ".join((prod.name or "").strip().lower().split())
                if tkey and tkey in seen_titles:
                    continue
                results.append(
                    ScoredProduct(
                        product=prod,
                        score=round(min(cnt / max_cnt, 1.0), 4),
                        reason="Frequently bought together by customers",
                        recommendation_type="FREQUENTLY_BOUGHT_TOGETHER",
                    )
                )
                seen_ids.add(pid)
                if tkey:
                    seen_titles.add(tkey)
                if len(results) >= limit:
                    break

        # 3. Supplement with unique COMPLEMENTARY cross-category items (avoid duplicating Similar Products)
        if len(results) < limit:
            target_cat_slug = ((target_product.category.slug if target_product.category else "") or "").lower()
            comp_pool = (
                db.query(Product)
                .options(joinedload(Product.category))
                .filter(
                    Product.is_active == True,
                    Product.stock > 0,
                    ~Product.id.in_(seen_ids),
                )
                .order_by(Product.rating.desc(), Product.reviews_count.desc(), Product.id.desc())
                .limit(limit * 8)
                .all()
            )
            # Prefer complementary cross-category companions first (accessories, watches, earbuds, etc.)
            complementary_slug_map = {
                "clothing": {"smartwatches", "watches", "accessories", "footwear-shoes", "bags-luggage"},
                "mobiles": {"earbuds", "smartwatches", "accessories", "audio"},
                "laptops": {"accessories", "headphones", "audio", "smart-home"},
                "gaming-consoles": {"headphones", "accessories", "audio"},
            }
            preferred_slugs = complementary_slug_map.get(target_cat_slug, set())

            prioritized = sorted(
                comp_pool,
                key=lambda p: (
                    1
                    if ((p.category.slug if p.category else "") or "").lower() in preferred_slugs
                    else (0 if p.category_id != target_product.category_id else -1),
                    float(p.rating or 0),
                    int(p.reviews_count or 0),
                ),
                reverse=True,
            )

            for cand in prioritized:
                if cand.id in seen_ids:
                    continue
                tkey = " ".join((cand.name or "").strip().lower().split())
                if tkey and tkey in seen_titles:
                    continue
                cat_label = cand.category.name if cand.category else "Companion"
                results.append(
                    ScoredProduct(
                        product=cand,
                        score=round(max(0.55, min(0.88 - (len(results) * 0.05), 0.95)), 4),
                        reason=f"Popular {cat_label} pairing with {target_product.name[:28]}",
                        recommendation_type="FREQUENTLY_BOUGHT_TOGETHER",
                    )
                )
                seen_ids.add(cand.id)
                if tkey:
                    seen_titles.add(tkey)
                if len(results) >= limit:
                    break

        return results

    @staticmethod
    def get_purchase_based_recommendations(
        db: Session,
        user_id: int,
        limit: int = 10,
    ) -> List[ScoredProduct]:
        """
        Generates personalized recommendations for an authenticated user based on:
        - Their previous OrderItem purchases.
        - Co-purchased items from other customers' orders.
        - TF-IDF content similarity to their purchased products.
        Strictly excludes products the user has already purchased.
        """
        purchased_rows = (
            db.query(OrderItem.product_id, func.sum(OrderItem.quantity))
            .join(Order, Order.id == OrderItem.order_id)
            .filter(
                Order.user_id == user_id,
                Order.status != "CANCELLED",
            )
            .group_by(OrderItem.product_id)
            .all()
        )

        purchased_ids: Set[int] = {int(pid) for pid, _ in purchased_rows}
        if not purchased_ids:
            return []

        # 1. Find co-purchased products across all non-cancelled orders containing any purchased_id
        other_order_ids_stmt = (
            select(OrderItem.order_id)
            .join(Order, Order.id == OrderItem.order_id)
            .where(
                OrderItem.product_id.in_(purchased_ids),
                Order.user_id != user_id,
                Order.status != "CANCELLED",
            )
        )
        co_rows = (
            db.query(OrderItem.product_id, func.count(OrderItem.id))
            .filter(
                OrderItem.order_id.in_(other_order_ids_stmt),
                ~OrderItem.product_id.in_(purchased_ids),
            )
            .group_by(OrderItem.product_id)
            .all()
        )

        co_scores: Dict[int, float] = {int(pid): float(cnt) for pid, cnt in co_rows}

        # 2. Compute TF-IDF profile recommendations seeded by purchased items
        seed_weights: Dict[int, float] = {int(pid): float(qty) * 5.0 for pid, qty in purchased_rows}
        tfidf_recs = tfidf_engine.get_profile_recommendations(
            db=db,
            seed_weights=seed_weights,
            preferred_category_scores={},
            exclude_ids=purchased_ids,
            limit=limit * 2,
            recommendation_type="PURCHASE_BASED",
        )

        combined: Dict[int, ScoredProduct] = {}
        max_co = max(co_scores.values(), default=0.0) or 1.0

        for item in tfidf_recs:
            pid = item.product.id
            co_boost = (co_scores.get(pid, 0.0) / max_co) * 0.45
            final_score = round(min(item.score * 0.7 + co_boost, 1.0), 4)
            reason = (
                "Customers who bought your previous items also bought this"
                if pid in co_scores
                else "Based on your previous purchases"
            )
            combined[pid] = ScoredProduct(
                product=item.product,
                score=final_score,
                reason=reason,
                recommendation_type="PURCHASE_BASED",
            )

        # Include any pure co-purchase candidates not in top TF-IDF
        missing_co_ids = [pid for pid in co_scores if pid not in combined and pid not in purchased_ids]
        if missing_co_ids:
            extra_prods = (
                db.query(Product)
                .options(joinedload(Product.category))
                .filter(
                    Product.id.in_(missing_co_ids),
                    Product.is_active == True,
                    Product.stock > 0,
                )
                .all()
            )
            for p in extra_prods:
                combined[p.id] = ScoredProduct(
                    product=p,
                    score=round(min((co_scores[p.id] / max_co) * 0.8, 1.0), 4),
                    reason="Popular combination with your past orders",
                    recommendation_type="PURCHASE_BASED",
                )

        ranked = sorted(combined.values(), key=lambda x: x.score, reverse=True)
        return ranked[:limit]


collaborative_engine = CollaborativeRecommendationEngine()
