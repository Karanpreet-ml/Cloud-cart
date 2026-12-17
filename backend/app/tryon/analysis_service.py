"""
Personalized Outfit Analysis (Multimodal Gemini Vision) & Complete-the-Look Recommendations.
- Analyzes BOTH the customer's appearance, style presentation (Menswear/Womenswear/Unisex),
  body proportions, skin tone/undertone, and the Virtual Try-On garment fit (styles, designs,
  green-shade palette, and complete look guidance).
- Only returns genuine VLM output; never fabricates placeholder AI analysis.
- Complementary & Complete-the-Look recommendations (pants, shoes, watches, jewellery, bags,
  accessories) query real active in-stock PostgreSQL products with zero duplicate cards.
"""
import json
import logging
import re
from typing import Any, Dict, List, Optional, Set

from google import genai
from google.genai import types
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.models.product import Product
from app.recommendation.tfidf_engine import ScoredProduct, tfidf_engine
from app.tryon.garment_classifier import CLOTHING_GARMENT_TYPES, evaluate_clothing_eligibility

logger = logging.getLogger("cloudcart.tryon.analysis")

_PANT_RE = re.compile(
    r"\b(?:jeans|pants?|trousers?|lowers?|joggers?|track\s*pants?|chinos?|shorts|leggings?|palazzo|skirt|culottes)\b"
)
_SHOE_RE = re.compile(
    r"\b(?:shoes?|sneakers?|boots?|loafers?|sandals?|slippers?|trainers?|heels?|flats|running\s+shoes?)\b"
)
_WATCH_RE = re.compile(r"\b(?:watch|watches|smart\s*watch(?:es)?|timepiece|chronograph)\b")
_JEWELLERY_RE = re.compile(
    r"\b(?:necklace|earrings?|bracelets?|bangles?|pendant|choker|anklet|jewellery|jewelry|finger\s+ring|rings?)\b"
)
_BAG_RE = re.compile(
    r"\b(?:handbag|backpack|tote\s+bag|tote|sling\s+bag|crossbody|clutch|satchel|duffel)\b"
)
_ACC_RE = re.compile(
    r"\b(?:belt|belts|wallet|sunglass(?:es)?|eyewear|cap|hat|beanie|scarf|stole|dupatta|tie|bow\s*tie)\b"
)
_NON_FASHION_RE = re.compile(
    r"\b(?:smartphone|mobile|phone|iphone|amoled|snapdragon|laptop|macbook|monitor|tv|router|pantone|warranty|cleaning\s+cloth|microfiber|mosquito|earbud|headphone|charger|adapter|usb\s+cable)\b"
)


def _norm_title(name: Optional[str]) -> str:
    return " ".join((name or "").strip().lower().split())


class TryOnAnalysisService:
    """Provides deep Vision-Language styling analysis and DB-backed outfit pairing."""

    @staticmethod
    def analyze_generated_outfit(
        generated_png_bytes: bytes,
        garment_name: str,
        garment_type: str,
        is_mock: bool = False,
        person_png_bytes: Optional[bytes] = None,
    ) -> Dict[str, Any]:
        """
        Uses Gemini Vision on the customer photo and generated try-on image to deliver:
        - Appearance profile (skin tone, undertone, Menswear/Womenswear/Unisex style presentation,
          body proportions, clothing fit)
        - Detailed outfit look & drape description
        - Personalized green shades & complementary color palette suited to skin tone
        - Recommended clothing styles, patterns, designs & actionable styling tips
        - Complete-the-look guidance (pants, shoes, watches, jewellery, bags, accessories)
        """
        empty_result: Dict[str, Any] = {
            "analysis_available": False,
            "reason": None,
            "outfit_description": None,
            "appearance_profile": None,
            "visible_colors": [],
            "recommended_green_shades": [],
            "recommended_colors": [],
            "recommended_styles_and_designs": [],
            "styling_suggestions": [],
            "complete_look_guidance": None,
        }

        if is_mock:
            empty_result["reason"] = (
                "Deep AI appearance, skin-tone, and outfit fit analysis requires a live TryOnCloud result."
            )
            return empty_result

        api_key = (settings.GEMINI_API_KEY or "").strip()
        if not api_key:
            empty_result["reason"] = "Vision-language model (GEMINI_API_KEY) is not configured."
            return empty_result

        prompt = (
            "You are a senior celebrity fashion stylist and computer-vision apparel analyst for CloudCart, "
            "experienced across menswear, womenswear, ethnic/fusion wear, footwear, and accessories.\n"
            f"The customer virtually tried on: '{garment_name}' (category: {garment_type}).\n"
            "Carefully inspect the attached customer photo(s) — analyzing ONLY real visual details present:\n"
            "1. Person's visible skin tone & undertone (warm, cool, neutral, or olive), fashion style presentation "
            "(Menswear | Womenswear | Unisex based on the garment and wearer), overall build / body proportions "
            "(shoulders, torso length, silhouette balance), and how the tried-on piece fits, drapes, or pairs.\n"
            "2. Specifically recommend 3–4 shades of GREEN (e.g., Forest Emerald, Sage Olive, Pine Moss, Deep Jade, Hunter Green) "
            "tailored to flatter their exact observed skin tone/undertone, explaining WHY each shade works.\n"
            "3. Recommend 3 additional flattering non-green colors, plus specific clothing styles, cuts, necklines, patterns, "
            "and fabric designs suited to their proportions and style presentation.\n"
            "4. Give clear, cohesive complete-outfit pairing guidance across ALL 6 categories: pants/bottoms, shoes/footwear, "
            "watches, jewellery, handbags/backpacks, and belts/sunglasses/accessories.\n\n"
            "Return STRICT JSON matching this exact schema (no markdown wrappers):\n"
            "{\n"
            '  "outfit_description": "2-3 sentence detailed visual assessment of look, drape, texture, and silhouette.",\n'
            '  "appearance_profile": {\n'
            '    "skin_tone": "concise observed skin complexion label (e.g. Warm Medium-Tan, Light Cool-Neutral)",\n'
            '    "undertone": "Warm | Cool | Neutral | Olive",\n'
            '    "style_presentation": "Menswear | Womenswear | Unisex",\n'
            '    "body_proportions": "1-2 sentences objectively describing shoulder width, torso-to-hip line, and build framing.",\n'
            '    "clothing_fit": "1-2 sentences evaluating shoulder seams, chest/torso ease, length, and overall drape/balance."\n'
            "  },\n"
            '  "visible_colors": [{"name": "Color Name", "hex": "#RRGGBB", "why": "role in current outfit"}],\n'
            '  "recommended_green_shades": [\n'
            '    {"name": "Specific Shade of Green", "hex": "#RRGGBB", "why": "how this green flatters the observed skin tone"}\n'
            "  ],\n"
            '  "recommended_colors": [\n'
            '    {"name": "Complementary Color", "hex": "#RRGGBB", "why": "how it balances the complexion & look"}\n'
            "  ],\n"
            '  "recommended_styles_and_designs": ["3-4 specific silhouettes, cuts, textures, or patterns suited to proportions"],\n'
            '  "styling_suggestions": ["3-4 practical outfit styling tips (layering, tuck, footwear balance, occasion versatility)"],\n'
            '  "complete_look_guidance": {\n'
            '    "pants": "specific cut and color of jeans, trousers, skirts, or palazzos to pair",\n'
            '    "shoes": "footwear silhouette and color (sneakers, loafers, heels, boots, flats) that balances proportions",\n'
            '    "watches": "dial color, case finish, and strap material (leather/metal) watch pairing",\n'
            '    "jewellery": "subtle chains, rings, earrings, or bracelets finish matching the skin undertone",\n'
            '    "bags": "handbag, crossbody, tote, or backpack silhouette and texture to carry",\n'
            '    "accessories": "belt, sunglasses, eyewear, or scarf/dupatta finishing touch"\n'
            "  }\n"
            "}"
        )

        contents_parts: List[Any] = []
        if person_png_bytes:
            contents_parts.append("Photo 1 (Customer original photo for skin tone & body proportions):")
            contents_parts.append(types.Part.from_bytes(data=person_png_bytes, mime_type="image/png"))
            contents_parts.append("Photo 2 (Generated Virtual Try-On result for fit & drape):")
        contents_parts.append(types.Part.from_bytes(data=generated_png_bytes, mime_type="image/png"))
        contents_parts.append(prompt)

        client = genai.Client(api_key=api_key)
        candidate_models = [settings.GEMINI_MODEL or "gemini-2.5-flash", "gemini-2.5-flash", "gemini-3.5-flash-lite"]
        for model_name in dict.fromkeys(candidate_models):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=contents_parts,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.2,
                    ),
                )
                data = json.loads(response.text)
                if data.get("outfit_description"):
                    return {
                        "analysis_available": True,
                        "model_used": model_name,
                        "outfit_description": data.get("outfit_description"),
                        "appearance_profile": data.get("appearance_profile"),
                        "visible_colors": data.get("visible_colors", []),
                        "recommended_green_shades": data.get("recommended_green_shades", []),
                        "recommended_colors": data.get("recommended_colors", []),
                        "recommended_styles_and_designs": data.get("recommended_styles_and_designs", []),
                        "styling_suggestions": data.get("styling_suggestions", []),
                        "complete_look_guidance": data.get("complete_look_guidance"),
                    }
            except Exception as exc:
                logger.warning(f"Gemini outfit analysis attempt failed on '{model_name}': {exc}")
                continue

        empty_result["reason"] = "Vision-language model temporarily unavailable."
        return empty_result

    @staticmethod
    def get_complementary_clothing(
        db: Session,
        product: Product,
        garment_type: str,
        limit: int = 6,
        exclude_ids: Optional[Set[int]] = None,
        exclude_titles: Optional[Set[str]] = None,
    ) -> List[ScoredProduct]:
        """
        Recommends unique, real, active, in-stock clothing products from PostgreSQL
        that complement the tried-on piece, supporting menswear, womenswear, and unisex apparel.
        """
        blocked_ids = set(exclude_ids or set()) | {product.id}
        blocked_titles = set(exclude_titles or set())
        if product.name:
            blocked_titles.add(_norm_title(product.name))

        active_products = (
            db.query(Product)
            .options(joinedload(Product.category))
            .filter(
                Product.is_active == True,
                Product.stock > 0,
                Product.id != product.id,
            )
            .all()
        )

        clothing_candidates: List[tuple[Product, str, str]] = []
        for cand in active_products:
            if cand.id in blocked_ids:
                continue
            nt = _norm_title(cand.name)
            if not nt or nt in blocked_titles:
                continue
            elig = evaluate_clothing_eligibility(cand)
            if elig.eligible and elig.garment_type in CLOTHING_GARMENT_TYPES:
                clothing_candidates.append((cand, elig.garment_type, elig.garment_label or "Apparel"))

        if not clothing_candidates:
            return []

        tfidf_scores: Dict[int, float] = {}
        try:
            sim_items = tfidf_engine.get_similar_products(db=db, product_id=product.id, limit=50)
            tfidf_scores = {s.product.id: s.score for s in sim_items}
        except Exception:
            pass

        scored: List[ScoredProduct] = []
        for cand, cand_gtype, cand_label in clothing_candidates:
            base_sim = tfidf_scores.get(cand.id, 0.25)
            is_complement = (
                (garment_type == "upper_body" and cand_gtype == "lower_body")
                or (garment_type == "lower_body" and cand_gtype == "upper_body")
                or (garment_type not in CLOTHING_GARMENT_TYPES and cand_gtype in CLOTHING_GARMENT_TYPES)
            )
            pair_boost = 0.40 if is_complement else 0.15
            final_score = round(min(base_sim + pair_boost, 1.0), 4)

            if is_complement:
                reason = f"Pairs effortlessly as a {cand_label} with this {garment_type.replace('_', ' ')}"
            else:
                reason = f"Alternative {cand_label} matching your outfit style"

            scored.append(
                ScoredProduct(
                    product=cand,
                    score=final_score,
                    reason=reason,
                    recommendation_type="COMPLEMENTARY_OUTFIT",
                )
            )

        scored.sort(key=lambda x: (x.score, float(x.product.rating or 0)), reverse=True)
        unique_scored: List[ScoredProduct] = []
        seen_ids: Set[int] = set()
        seen_titles: Set[str] = set()
        for item in scored:
            nt = _norm_title(item.product.name)
            if item.product.id in seen_ids or nt in seen_titles:
                continue
            seen_ids.add(item.product.id)
            seen_titles.add(nt)
            unique_scored.append(item)
            if len(unique_scored) >= limit:
                break
        return unique_scored

    @staticmethod
    def get_complete_look_recommendations(
        db: Session,
        product: Product,
        garment_type: str,
        limit_per_bucket: int = 4,
    ) -> Dict[str, List[ScoredProduct]]:
        """
        Builds real, database-backed outfit completion recommendations across 6 unique slots:
        - pants: matching jeans, trousers, lowers, joggers, skirts, palazzos
        - shoes: sneakers, loafers, boots, heels, sandals, footwear
        - watches: analog watches & smart watches
        - jewellery: necklaces, earrings, bracelets, rings, bangles
        - bags: handbags, backpacks, totes, crossbody bags, clutches
        - accessories: belts, sunglasses, eyewear, caps, scarves, wallets
        Strictly returns active, in-stock DB products with zero cross-bucket duplicates.
        """
        active_products = (
            db.query(Product)
            .options(joinedload(Product.category))
            .filter(
                Product.is_active == True,
                Product.stock > 0,
                Product.id != product.id,
            )
            .all()
        )

        tfidf_scores: Dict[int, float] = {}
        try:
            sim_items = tfidf_engine.get_similar_products(db=db, product_id=product.id, limit=80)
            tfidf_scores = {s.product.id: s.score for s in sim_items}
        except Exception:
            pass

        buckets: Dict[str, List[ScoredProduct]] = {
            "pants": [],
            "shoes": [],
            "watches": [],
            "jewellery": [],
            "bags": [],
            "accessories": [],
        }

        used_ids: Set[int] = {product.id}
        used_titles: Set[str] = {_norm_title(product.name)}

        for cand in active_products:
            nt = _norm_title(cand.name)
            if cand.id in used_ids or not nt or nt in used_titles:
                continue

            cat_slug = ((cand.category.slug if cand.category else "") or "").lower()
            cat_name = ((cand.category.name if cand.category else "") or "").lower()
            text = f"{cand.name or ''} {cand.brand or ''} {cat_name}".lower()
            base_score = round(max(0.45, min(tfidf_scores.get(cand.id, 0.50) + 0.25, 1.0)), 4)

            if _NON_FASHION_RE.search(text):
                continue

            elig = evaluate_clothing_eligibility(cand)
            is_lower_clothing = elig.eligible and elig.garment_type == "lower_body"

            if is_lower_clothing:
                used_ids.add(cand.id)
                used_titles.add(nt)
                buckets["pants"].append(
                    ScoredProduct(
                        product=cand,
                        score=round(min(base_score + 0.15, 1.0), 4),
                        reason=f"Matching {elig.garment_label or 'bottoms'} to complete this {garment_type.replace('_', ' ')}",
                        recommendation_type="COMPLETE_LOOK_PANTS",
                    )
                )
                continue

            if cat_slug in ("footwear-shoes", "footwear", "shoes", "sneakers") or _SHOE_RE.search(text):
                used_ids.add(cand.id)
                used_titles.add(nt)
                buckets["shoes"].append(
                    ScoredProduct(
                        product=cand,
                        score=base_score,
                        reason="Balances the silhouette with coordinated footwear",
                        recommendation_type="COMPLETE_LOOK_SHOES",
                    )
                )
                continue

            if cat_slug in ("watches", "smartwatches", "smart-watches") or _WATCH_RE.search(text):
                used_ids.add(cand.id)
                used_titles.add(nt)
                buckets["watches"].append(
                    ScoredProduct(
                        product=cand,
                        score=base_score,
                        reason="Elevates the wrist with clean dial & strap contrast",
                        recommendation_type="COMPLETE_LOOK_WATCHES",
                    )
                )
                continue

            if cat_slug in ("jewellery", "jewelry") or _JEWELLERY_RE.search(text):
                used_ids.add(cand.id)
                used_titles.add(nt)
                buckets["jewellery"].append(
                    ScoredProduct(
                        product=cand,
                        score=base_score,
                        reason="Refined metallic or statement jewellery accent for the outfit",
                        recommendation_type="COMPLETE_LOOK_JEWELLERY",
                    )
                )
                continue

            if cat_slug in ("bags", "handbags", "backpacks", "handbags-backpacks") or _BAG_RE.search(text):
                used_ids.add(cand.id)
                used_titles.add(nt)
                buckets["bags"].append(
                    ScoredProduct(
                        product=cand,
                        score=base_score,
                        reason="Functional bag silhouette proportioned to complement this look",
                        recommendation_type="COMPLETE_LOOK_BAGS",
                    )
                )
                continue

            if cat_slug in ("fashion-accessories", "eyewear", "sunglasses", "belts") or _ACC_RE.search(text):
                used_ids.add(cand.id)
                used_titles.add(nt)
                buckets["accessories"].append(
                    ScoredProduct(
                        product=cand,
                        score=base_score,
                        reason="Finishing fashion accessory for a cohesive head-to-toe look",
                        recommendation_type="COMPLETE_LOOK_ACCESSORIES",
                    )
                )

        for key in buckets:
            buckets[key].sort(key=lambda x: (x.score, float(x.product.rating or 0)), reverse=True)
            buckets[key] = buckets[key][:limit_per_bucket]

        return buckets


tryon_analysis_service = TryOnAnalysisService()
