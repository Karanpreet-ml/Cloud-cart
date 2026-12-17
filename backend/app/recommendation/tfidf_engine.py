"""
TF-IDF & Cosine Similarity Content-Based Recommendation Engine.
Uses Scikit-learn TfidfVectorizer and cosine_similarity with thread-safe TTL caching.
Stores lightweight immutable metadata in cache and hydrates live Product ORM objects
from the active request Session to avoid DetachedInstanceError and stale stock/prices.
"""
import time
import threading
import logging
from typing import Dict, List, Optional, Set, Tuple
from dataclasses import dataclass

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity
from sqlalchemy.orm import Session, joinedload

from app.models.product import Product

logger = logging.getLogger("cloudcart.recommendation.tfidf")


@dataclass
class CachedProductMeta:
    id: int
    name: str
    brand: Optional[str]
    category_id: int
    category_name: str
    rating: float


@dataclass
class ScoredProduct:
    product: Product
    score: float
    reason: str
    recommendation_type: str


class TFIDFRecommendationEngine:
    """
    Content-based recommendation engine using TF-IDF (unigrams + bigrams)
    and Cosine Similarity over product names, brands, categories, and descriptions.
    """

    CACHE_TTL_SECONDS = 120

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._last_built: float = 0.0
        self._vectorizer: Optional[TfidfVectorizer] = None
        self._tfidf_matrix = None
        self._product_ids: List[int] = []
        self._id_to_idx: Dict[int, int] = {}
        self._meta_by_id: Dict[int, CachedProductMeta] = {}

    def invalidate_cache(self) -> None:
        """Clears the cached TF-IDF matrix so the next request rebuilds it from PostgreSQL."""
        with self._lock:
            self._last_built = 0.0
            self._vectorizer = None
            self._tfidf_matrix = None
            self._product_ids = []
            self._id_to_idx = {}
            self._meta_by_id = {}

    @staticmethod
    def _build_document(product: Product) -> str:
        """
        Constructs a weighted text document for TF-IDF vectorization:
        - Product name (3x weight)
        - Brand & Category name (2x weight)
        - Description & metadata keywords (1x weight)
        """
        name = (product.name or "").strip()
        brand = (product.brand or "").strip()
        cat_name = product.category.name if product.category else ""
        desc = (product.description or "").strip()

        keywords = ""
        if isinstance(product.source_metadata, dict):
            ai_cat = product.source_metadata.get("ai_categorization") or {}
            if isinstance(ai_cat, dict):
                keywords = f"{ai_cat.get('category_name', '')} {ai_cat.get('subcategory', '')}"

        parts = [
            name, name, name,
            brand, brand,
            cat_name, cat_name,
            keywords,
            desc,
        ]
        return " ".join(p for p in parts if p).strip()

    def _ensure_index(self, db: Session) -> None:
        """Builds or refreshes the TF-IDF matrix if the cache is empty or expired."""
        now = time.time()
        with self._lock:
            if (
                self._tfidf_matrix is not None
                and (now - self._last_built) < self.CACHE_TTL_SECONDS
            ):
                return

            products = (
                db.query(Product)
                .options(joinedload(Product.category))
                .filter(Product.is_active == True)
                .order_by(Product.id.asc())
                .all()
            )

            if not products:
                self._product_ids = []
                self._id_to_idx = {}
                self._meta_by_id = {}
                self._tfidf_matrix = None
                self._last_built = now
                return

            corpus = [self._build_document(p) for p in products]
            vectorizer = TfidfVectorizer(
                stop_words="english",
                ngram_range=(1, 2),
                max_features=5000,
                sublinear_tf=True,
            )
            matrix = vectorizer.fit_transform(corpus)

            self._vectorizer = vectorizer
            self._tfidf_matrix = matrix
            self._product_ids = [p.id for p in products]
            self._id_to_idx = {p.id: idx for idx, p in enumerate(products)}
            self._meta_by_id = {
                p.id: CachedProductMeta(
                    id=p.id,
                    name=p.name or "",
                    brand=p.brand,
                    category_id=p.category_id,
                    category_name=p.category.name if p.category else "",
                    rating=float(p.rating or 4.5),
                )
                for p in products
            }
            self._last_built = now
            logger.info(f"Rebuilt TF-IDF recommendation index with {len(products)} active products.")

    @staticmethod
    def _normalize_title_key(name: Optional[str]) -> str:
        return " ".join((name or "").strip().lower().split())

    @staticmethod
    def _hydrate_products(
        db: Session,
        ranked_meta: List[Tuple[float, int, str]],
        limit: int,
        recommendation_type: str,
    ) -> List[ScoredProduct]:
        """Hydrates unique, active, in-stock Product ORM instances from the active DB session."""
        if not ranked_meta:
            return []
        candidate_ids = [pid for _, pid, _ in ranked_meta[: limit * 4]]
        live_products = {
            p.id: p
            for p in db.query(Product)
            .options(joinedload(Product.category))
            .filter(
                Product.id.in_(candidate_ids),
                Product.is_active == True,
                Product.stock > 0,
            )
            .all()
        }
        results: List[ScoredProduct] = []
        seen_ids: Set[int] = set()
        seen_titles: Set[str] = set()
        for score, pid, reason in ranked_meta:
            prod = live_products.get(pid)
            if not prod or prod.id in seen_ids:
                continue
            title_key = " ".join((prod.name or "").strip().lower().split())
            if title_key and title_key in seen_titles:
                continue
            seen_ids.add(prod.id)
            if title_key:
                seen_titles.add(title_key)
            results.append(
                ScoredProduct(
                    product=prod,
                    score=round(min(score, 1.0), 4),
                    reason=reason,
                    recommendation_type=recommendation_type,
                )
            )
            if len(results) >= limit:
                break
        return results

    def get_similar_products(
        self,
        db: Session,
        product_id: int,
        limit: int = 8,
        exclude_ids: Optional[Set[int]] = None,
    ) -> List[ScoredProduct]:
        """
        Returns products most similar to `product_id` using TF-IDF cosine similarity,
        prioritizing in-stock items and matching categories.
        """
        self._ensure_index(db)
        with self._lock:
            if self._tfidf_matrix is None or product_id not in self._id_to_idx:
                return []

            target_idx = self._id_to_idx[product_id]
            target_meta = self._meta_by_id[product_id]
            target_vec = self._tfidf_matrix[target_idx]
            sims = cosine_similarity(target_vec, self._tfidf_matrix).flatten()

            excluded = set(exclude_ids or set())
            excluded.add(product_id)
            target_title_key = self._normalize_title_key(target_meta.name)

            ranked: List[Tuple[float, int, str]] = []
            for idx, pid in enumerate(self._product_ids):
                if pid in excluded:
                    continue
                cand = self._meta_by_id[pid]
                if target_title_key and self._normalize_title_key(cand.name) == target_title_key:
                    continue
                sim_score = float(sims[idx])
                same_cat = cand.category_id == target_meta.category_id
                same_brand = (
                    bool(cand.brand and target_meta.brand)
                    and cand.brand.lower() == target_meta.brand.lower()
                )

                combined = sim_score
                if same_cat:
                    combined += 0.15
                if same_brand:
                    combined += 0.08

                if same_brand and same_cat:
                    reason = f"Same brand & category as {target_meta.name[:35]}"
                elif same_cat:
                    cat_label = target_meta.category_name or "this category"
                    reason = f"Similar in {cat_label}"
                else:
                    reason = f"Similar specs & keywords to {target_meta.name[:35]}"

                ranked.append((combined, pid, reason))

            ranked.sort(key=lambda x: (x[0], self._meta_by_id[x[1]].rating), reverse=True)

        return self._hydrate_products(db, ranked, limit, "SIMILAR_PRODUCTS")

    def get_profile_recommendations(
        self,
        db: Session,
        seed_weights: Dict[int, float],
        preferred_category_scores: Dict[int, float],
        exclude_ids: Optional[Set[int]] = None,
        limit: int = 12,
        recommendation_type: str = "PERSONALIZED",
    ) -> List[ScoredProduct]:
        """
        Builds a weighted TF-IDF user profile vector from interacted products (`seed_weights`),
        computes cosine similarity against all available catalog products, and boosts
        items matching the user's preferred categories.
        """
        self._ensure_index(db)
        with self._lock:
            if self._tfidf_matrix is None:
                return []

            excluded = set(exclude_ids or set())
            valid_seeds = [
                (self._id_to_idx[pid], w)
                for pid, w in seed_weights.items()
                if pid in self._id_to_idx and w > 0
            ]

            sims = np.zeros(len(self._product_ids), dtype=float)
            if valid_seeds:
                weights_arr = np.array([w for _, w in valid_seeds], dtype=float)
                indices = [idx for idx, _ in valid_seeds]
                seed_matrix = self._tfidf_matrix[indices]
                profile_vec = np.asarray(seed_matrix.T.dot(weights_arr)).reshape(1, -1)
                norm = np.linalg.norm(profile_vec)
                if norm > 0:
                    profile_vec = profile_vec / norm
                    sims = cosine_similarity(profile_vec, self._tfidf_matrix).flatten()

            max_cat_score = max(preferred_category_scores.values(), default=0.0) or 1.0

            ranked: List[Tuple[float, int, str]] = []
            for idx, pid in enumerate(self._product_ids):
                if pid in excluded:
                    continue
                cand = self._meta_by_id[pid]
                content_sim = float(sims[idx])
                cat_pref = preferred_category_scores.get(cand.category_id, 0.0)
                cat_boost = (cat_pref / max_cat_score) * 0.35 if cat_pref > 0 else 0.0
                rating_boost = (cand.rating / 5.0) * 0.08

                total_score = content_sim + cat_boost + rating_boost

                if cat_pref > 0 and content_sim >= 0.12:
                    cat_name = cand.category_name or "your interests"
                    reason = f"Matches your interest in {cat_name}"
                elif cat_pref > 0:
                    cat_name = cand.category_name or "preferred category"
                    reason = f"Top pick in {cat_name}"
                elif content_sim >= 0.1:
                    reason = "Similar to items you recently explored"
                else:
                    reason = "Highly rated in catalog"

                ranked.append((total_score, pid, reason))

            ranked.sort(key=lambda x: (x[0], self._meta_by_id[x[1]].rating), reverse=True)

        return self._hydrate_products(db, ranked, limit, recommendation_type)


tfidf_engine = TFIDFRecommendationEngine()
