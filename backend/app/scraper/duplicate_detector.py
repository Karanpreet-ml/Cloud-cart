"""
Product Duplicate Detection and Title Normalization Engine (Prompt 2).
Uses SHA-256 fingerprinting for exact matching, RapidFuzz for fuzzy similarity,
and variant preservation (storage capacities, colors, chips/generations).
"""
import re
import hashlib
import logging
from decimal import Decimal
from typing import Dict, Any, Optional, Set
from dataclasses import dataclass
from sqlalchemy.orm import Session
from rapidfuzz import fuzz

from app.models.product import Product
from app.scraper import config

logger = logging.getLogger("cloudcart.scraper.duplicates")


@dataclass
class DuplicateCheckResult:
    is_exact_duplicate: bool
    is_flagged_duplicate: bool
    duplicate_of_id: Optional[int]
    similarity_score: Optional[Decimal]
    reason: Optional[str]
    title_fingerprint: str
    is_variant: bool = False


class DuplicateDetector:
    """
    Implements reliable duplicate detection with variant discrimination:
    1. Checks marketplace product ID (source_platform, source_id).
    2. Computes normalized SHA-256 title fingerprint.
    3. Uses RapidFuzz token_sort_ratio for fuzzy matching.
    4. VARIANT PROTECTION: Prevents auto-merging different storage (128GB vs 256GB),
       colors (Space Gray vs Silver), or generations (M2 vs M3).
    """

    # Common filler words to strip for fuzzy comparison (preserving variant tokens!)
    STOP_WORDS = {
        "the", "a", "an", "and", "or", "with", "for", "in", "on", "by", "from",
        "official", "genuine", "authentic", "brand", "new", "original", "latest",
        "edition", "pack", "of", "warranty"
    }

    # Variant patterns to extract and preserve
    STORAGE_PATTERN = re.compile(r"\b(\d+\s*(?:gb|tb|mb))\b", re.IGNORECASE)
    COLOR_PATTERN = re.compile(
        r"\b(black|white|silver|space\s+gray|midnight|starlight|blue|red|gold|green|purple|yellow|rose\s+gold|titanium|graphite)\b",
        re.IGNORECASE,
    )
    CHIP_PATTERN = re.compile(
        r"\b(m1|m2|m3|m4|i3|i5|i7|i9|ryzen\s*\d+|gen\s*\d+|v\d+|pro|max|ultra|plus|mini)\b",
        re.IGNORECASE,
    )

    @classmethod
    def normalize_title(cls, raw_title: str) -> str:
        """
        Normalizes title for SHA-256 fingerprinting:
        - Lowercases
        - Removes special symbols except alphanumeric and hyphens
        - Normalizes whitespace
        """
        if not raw_title:
            return ""
        cleaned = raw_title.lower()
        cleaned = re.sub(r"[^\w\s\-]", " ", cleaned)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        return cleaned

    @classmethod
    def compute_title_fingerprint(cls, normalized_title: str) -> str:
        """Computes SHA-256 hash of the normalized title."""
        return hashlib.sha256(normalized_title.encode("utf-8")).hexdigest()

    @classmethod
    def extract_variant_signatures(cls, text: str) -> Dict[str, Set[str]]:
        """
        Extracts variant tokens (storage, color, chip generation) from title.
        Used to prevent falsely merging distinct product variations.
        """
        text_lower = text.lower()
        storage = set(m.replace(" ", "") for m in cls.STORAGE_PATTERN.findall(text_lower))
        colors = set(m.replace(" ", "") for m in cls.COLOR_PATTERN.findall(text_lower))
        chips = set(m.replace(" ", "") for m in cls.CHIP_PATTERN.findall(text_lower))
        return {
            "storage": storage,
            "colors": colors,
            "chips": chips,
        }

    @classmethod
    def are_variants_distinct(cls, sig_a: Dict[str, Set[str]], sig_b: Dict[str, Set[str]]) -> bool:
        """
        Returns True if two products clearly represent different variants
        (e.g. different storage size or different model chip).
        """
        # If both specify storage, and they differ -> distinct variants
        if sig_a["storage"] and sig_b["storage"] and sig_a["storage"] != sig_b["storage"]:
            return True
        # If both specify chips/generation, and they differ -> distinct variants
        if sig_a["chips"] and sig_b["chips"] and sig_a["chips"] != sig_b["chips"]:
            return True
        # If both specify colors, and they differ -> distinct variants
        if sig_a["colors"] and sig_b["colors"] and sig_a["colors"] != sig_b["colors"]:
            return True
        return False

    @classmethod
    def check_duplicate(
        cls,
        db: Session,
        incoming: Dict[str, Any],
        similarity_threshold: float = config.FUZZY_SIMILARITY_THRESHOLD,
    ) -> DuplicateCheckResult:
        """
        Performs exhaustive duplicate check against existing products in database.
        """
        raw_title = incoming.get("title") or incoming.get("name", "")
        norm_title = cls.normalize_title(raw_title)
        fingerprint = cls.compute_title_fingerprint(norm_title)
        incoming_variants = cls.extract_variant_signatures(raw_title)

        platform = incoming.get("source_platform")
        source_id = incoming.get("source_id")

        # Step 1: Check marketplace product ID before inserting
        if platform and source_id:
            existing_by_id = (
                db.query(Product)
                .filter(Product.source_platform == platform, Product.source_id == source_id)
                .first()
            )
            if existing_by_id:
                return DuplicateCheckResult(
                    is_exact_duplicate=True,
                    is_flagged_duplicate=False,
                    duplicate_of_id=existing_by_id.id,
                    similarity_score=Decimal("100.00"),
                    reason=f"Exact marketplace ID match: {platform} {source_id}",
                    title_fingerprint=fingerprint,
                )

        # Step 2: Check exact SHA-256 title fingerprint match
        existing_by_fingerprint = (
            db.query(Product)
            .filter(Product.title_fingerprint == fingerprint)
            .first()
        )
        if existing_by_fingerprint:
            return DuplicateCheckResult(
                is_exact_duplicate=True,
                is_flagged_duplicate=False,
                duplicate_of_id=existing_by_fingerprint.id,
                similarity_score=Decimal("100.00"),
                reason="Exact normalized SHA-256 title match",
                title_fingerprint=fingerprint,
            )

        # Step 3: RapidFuzz token similarity search against existing active catalog
        existing_products = (
            db.query(Product.id, Product.name, Product.brand)
            .filter(Product.is_active == True)
            .all()
        )

        highest_score = 0.0
        candidate_prod_id = None
        candidate_name = ""

        for p_id, p_name, p_brand in existing_products:
            # Token sort ratio accounts for word order differences
            score = fuzz.token_sort_ratio(norm_title, cls.normalize_title(p_name))
            if score > highest_score:
                highest_score = score
                candidate_prod_id = p_id
                candidate_name = p_name

        if highest_score >= similarity_threshold and candidate_prod_id:
            candidate_variants = cls.extract_variant_signatures(candidate_name)
            
            # Step 4: Variant Protection - check if different storage, color, chip
            if cls.are_variants_distinct(incoming_variants, candidate_variants):
                logger.info(
                    f"Product '{raw_title}' has {highest_score:.1f}% similarity with '{candidate_name}', "
                    f"but detected distinct hardware variant signatures. Allowed as distinct variation."
                )
                return DuplicateCheckResult(
                    is_exact_duplicate=False,
                    is_flagged_duplicate=False,
                    duplicate_of_id=None,
                    similarity_score=Decimal(str(round(highest_score, 2))),
                    reason="Distinct product variation detected",
                    title_fingerprint=fingerprint,
                    is_variant=True,
                )

            # High similarity and identical/unspecified variants -> Flag for Admin Review
            return DuplicateCheckResult(
                is_exact_duplicate=False,
                is_flagged_duplicate=True,
                duplicate_of_id=candidate_prod_id,
                similarity_score=Decimal(str(round(highest_score, 2))),
                reason=f"Fuzzy duplicate flagged ({highest_score:.1f}% similarity to #{candidate_prod_id} '{candidate_name[:40]}...')",
                title_fingerprint=fingerprint,
            )

        # Clean, unique product
        return DuplicateCheckResult(
            is_exact_duplicate=False,
            is_flagged_duplicate=False,
            duplicate_of_id=None,
            similarity_score=Decimal(str(round(highest_score, 2))) if highest_score > 0 else None,
            reason=None,
            title_fingerprint=fingerprint,
        )
