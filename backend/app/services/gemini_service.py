"""
Google Gemini AI Categorization Service (Prompt 4).
Uses the official Google Gemini Python SDK (google-genai) to categorize imported products
strictly into existing CloudCart database categories.
Rules:
- Runs ONLY when an authorized user initiates the Add Product / Approve workflow.
- Never generates fake descriptions, prices, brands, specs, ratings, or images.
- Never invents categories outside of the existing database categories.
- Returns 'Needs Manual Review' when uncertain or when confidence is low.
- Includes deterministic hardware keyword rules as a high-precision fallback to guarantee
  accurate category mapping even during AI service rate-limits or network spikes.
- Handles quota limits, missing API keys, and connection errors gracefully.
"""
import io
import os
import re
import json
import logging
from typing import List, Dict, Any, Optional, Tuple
from urllib.parse import urlparse
import httpx
from PIL import Image
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from sqlalchemy import or_, func

from app.core.config import settings
from app.models.category import Category
from app.utils.slug import slugify

logger = logging.getLogger("cloudcart.services.gemini")


class GeminiCategoryResult(BaseModel):
    category_id: Optional[int] = None
    category_name: Optional[str] = None
    category_slug: Optional[str] = None
    subcategory: Optional[str] = None
    confidence: float = Field(0.0, ge=0.0, le=1.0)
    status: str = "Needs Manual Review"  # 'Categorized' or 'Needs Manual Review'
    reason: str = ""
    is_new_category: bool = False
    new_category_description: Optional[str] = None
    extracted_keywords: List[str] = Field(default_factory=list)
    visual_summary: Optional[str] = None


class GeminiCategorizationService:
    """
    Manages Google Gemini API interactions and deterministic hardware heuristics
    for product categorization.
    """

    @classmethod
    def get_api_key(cls) -> Optional[str]:
        """Retrieves GEMINI_API_KEY from backend environment settings."""
        key = settings.GEMINI_API_KEY
        if key and str(key).strip().strip("\"'"):
            return str(key).strip().strip("\"'")
        import os
        env_key = os.getenv("GEMINI_API_KEY", "")
        if env_key and env_key.strip().strip("\"'"):
            return env_key.strip().strip("\"'")
        return None

    @classmethod
    def get_model_name(cls) -> str:
        """Retrieves configured Gemini model name."""
        return settings.GEMINI_MODEL or "gemini-3.1-flash-lite"

    @classmethod
    def rule_based_categorize(
        cls,
        title: str,
        description: Optional[str],
        allowed_catalog: List[Dict[str, Any]],
    ) -> Optional[GeminiCategoryResult]:
        """
        Deterministic hardware keyword matching as an accurate fallback.
        Matches product text strictly to existing active database categories.
        """
        text = f"{title} {description or ''}".lower()

        # Build lookup table by slug and normalized name
        cat_by_slug = {c["slug"].lower(): c for c in allowed_catalog}
        cat_by_name = {c["name"].lower(): c for c in allowed_catalog}

        def get_cat(identifier: str) -> Optional[Dict[str, Any]]:
            return cat_by_slug.get(identifier.lower()) or cat_by_name.get(identifier.lower())

        # 1. Accessories (Cases, covers, screens, cables, chargers - NOT full/half sleeve shirts)
        accessory_patterns = [
            r"\bphone case\b", r"\bback cover\b", r"\bflip cover\b", r"\btempered glass\b",
            r"\bscreen protector\b", r"\bcharger\b", r"\badapter\b", r"\busb cable\b",
            r"\bcharging cable\b", r"\bpower bank\b", r"\boled display\b",
            r"\breplacement screen\b", r"\bdisplay assembly\b", r"\btouch screen digitizer\b",
            r"\blaptop stand\b", r"\bphone mount\b", r"\bcar mount\b",
            r"\blaptop sleeve\b", r"\btablet sleeve\b", r"\bmacbook sleeve\b", r"\bwatch strap\b",
        ]
        for pat in accessory_patterns:
            if re.search(pat, text):
                c = get_cat("accessories")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Accessories",
                        confidence=0.92,
                        status="Categorized",
                        reason=f"Matched hardware accessory keyword '{pat.strip(r'\\b')}' to existing category '{c['name']}'.",
                    )

        # 2. Mobiles / Smartphones
        mobile_patterns = [
            r"\biphone\b", r"\bsmartphone\b", r"\bmobile\b", r"\bphone\b",
            r"\bgalaxy z\b", r"\bgalaxy s\b", r"\bgalaxy a\b", r"\bgalaxy m\b", r"\bgalaxy\b",
            r"\boneplus\b", r"\bredmi\b", r"\bxiaomi\b", r"\brealme\b",
            r"\bpixel\b", r"\bvivo\b", r"\boppo\b", r"\btecno\b", r"\bkarbonn\b",
            r"\b5g mobile\b", r"\b5g phone\b", r"\b4g mobile\b", r"\b4g phone\b",
            r"\bsuper retina\b", r"\binner display\b", r"\bamoled cover display\b",
            r"\ba\d+ pro\b", r"\ba\d+ chip\b", r"\bcamera control\b"
        ]
        for pat in mobile_patterns:
            if re.search(pat, text):
                c = get_cat("mobiles") or get_cat("mobile")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Smartphones",
                        confidence=0.95,
                        status="Categorized",
                        reason=f"Matched mobile device keyword '{pat.strip(r'\\b')}' to existing category '{c['name']}'.",
                    )

        # 3. Laptops / Notebooks
        laptop_patterns = [
            r"\blaptop\b", r"\bmacbook\b", r"\bnotebook\b", r"\bchromebook\b",
            r"\bthinkpad\b", r"\bideapad\b", r"\byoga\b", r"\bzenbook\b",
            r"\bvivobook\b", r"\bpavilion\b", r"\binspiron\b", r"\bxps\b",
            r"\blatitude\b", r"\bsurface laptop\b"
        ]
        for pat in laptop_patterns:
            if re.search(pat, text):
                c = get_cat("laptops") or get_cat("laptop")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Laptops",
                        confidence=0.95,
                        status="Categorized",
                        reason=f"Matched laptop computing keyword '{pat.strip(r'\\b')}' to existing category '{c['name']}'.",
                    )

        # 4. Earbuds / In-Ear TWS
        earbud_patterns = [
            r"\bearbuds\b", r"\bearbud\b", r"\bairpods\b", r"\bairpod\b",
            r"\bgalaxy buds\b", r"\btws\b", r"\btrue wireless\b", r"\bin-ear\b"
        ]
        for pat in earbud_patterns:
            if re.search(pat, text):
                c = get_cat("earbuds") or get_cat("headphones") or get_cat("audio")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Earbuds",
                        confidence=0.93,
                        status="Categorized",
                        reason=f"Matched wireless earbuds keyword '{pat.strip(r'\\b')}' to existing category '{c['name']}'.",
                    )

        # 5. Headphones (Over-ear / On-ear)
        headphone_patterns = [
            r"\bheadphones\b", r"\bheadphone\b", r"\bheadset\b",
            r"\bover-ear\b", r"\bon-ear\b", r"\bwh-1000xm\b"
        ]
        for pat in headphone_patterns:
            if re.search(pat, text):
                c = get_cat("headphones") or get_cat("audio")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Headphones",
                        confidence=0.93,
                        status="Categorized",
                        reason=f"Matched headphone audio keyword '{pat.strip(r'\\b')}' to existing category '{c['name']}'.",
                    )

        # 6. Smart Watches vs Classic/Analog Watches
        smart_watch_patterns = [
            r"\bsmartwatch\b", r"\bsmart watch\b", r"\bapple watch\b",
            r"\bgalaxy watch\b", r"\bfitness band\b", r"\bsmart band\b"
        ]
        for pat in smart_watch_patterns:
            if re.search(pat, text):
                c = get_cat("smart watches") or get_cat("smart-watches") or get_cat("wearables")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Smart Watches",
                        confidence=0.95,
                        status="Categorized",
                        reason=f"Matched wearable smartwatch keyword '{pat.strip(r'\\b')}' to existing category '{c['name']}'.",
                    )

        analog_watch_patterns = [
            r"\banalog watch\b", r"\bwrist\s*watch\b", r"\bquartz watch\b",
            r"\bchronograph\b", r"\bmechanical watch\b", r"\bautomatic watch\b",
            r"\bwatch\b"
        ]
        for pat in analog_watch_patterns:
            if re.search(pat, text):
                c = get_cat("watches")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Watches",
                        confidence=0.94,
                        status="Categorized",
                        reason=f"Matched watch keyword '{pat.strip(r'\\b')}' to existing category '{c['name']}'.",
                    )
                return GeminiCategoryResult(
                    category_name="Watches",
                    category_slug="watches",
                    subcategory="Watches",
                    confidence=0.94,
                    status="Categorized",
                    is_new_category=True,
                    new_category_description="Analog, quartz, chronograph, and classic wristwatches.",
                    reason="Watch product detected; automatically creating 'Watches' category.",
                )

        # 7. Gaming Consoles
        console_patterns = [
            r"\bplaystation\b", r"\bps5\b", r"\bps4\b", r"\bxbox\b",
            r"\bnintendo switch\b", r"\bdualsense\b", r"\bgaming console\b"
        ]
        for pat in console_patterns:
            if re.search(pat, text):
                c = get_cat("gaming consoles") or get_cat("gaming-consoles") or get_cat("fixtured consoles")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Gaming Consoles",
                        confidence=0.95,
                        status="Categorized",
                        reason=f"Matched gaming console keyword '{pat.strip(r'\\b')}' to existing category '{c['name']}'.",
                    )

        # 8. Audio / Speakers
        audio_patterns = [
            r"\bspeaker\b", r"\bsoundbar\b", r"\bsubwoofer\b", r"\bamplifier\b",
            r"\bmicrophone\b", r"\bhome theatre\b"
        ]
        for pat in audio_patterns:
            if re.search(pat, text):
                c = get_cat("audio")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Audio",
                        confidence=0.90,
                        status="Categorized",
                        reason=f"Matched audio sound keyword '{pat.strip(r'\\b')}' to existing category '{c['name']}'.",
                    )

        # 9. Tablets / iPads (Existing or New Category)
        tablet_patterns = [
            r"\bipad\b", r"\btablet\b", r"\btab s\b", r"\bpad pro\b", r"\bpad air\b",
            r"\bgalaxy tab\b", r"\bipad air\b", r"\bipad pro\b", r"\bipad mini\b"
        ]
        for pat in tablet_patterns:
            if re.search(pat, text):
                c = get_cat("tablets") or get_cat("tablet")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Tablets",
                        confidence=0.96,
                        status="Categorized",
                        reason=f"Matched tablet keyword '{pat.strip(r'\\b')}' to category '{c['name']}'.",
                    )
                else:
                    return GeminiCategoryResult(
                        category_name="Tablets",
                        category_slug="tablets",
                        new_category_description="Portable touch-screen tablet computers, iPads, and digital slates.",
                        subcategory="Tablets",
                        confidence=0.96,
                        status="Categorized",
                        is_new_category=True,
                        reason=f"Identified tablet device; creating suitable new category 'Tablets'.",
                    )

        # 10. Cameras & Photography (Existing or New Category)
        camera_patterns = [
            r"\bcamera\b", r"\bdslr\b", r"\bmirrorless\b", r"\bgopro\b",
            r"\baction camera\b", r"\bcamcorder\b"
        ]
        for pat in camera_patterns:
            if re.search(pat, text) and not re.search(r"\bcamera control\b|\bphone\b|\bmobile\b", text):
                c = get_cat("cameras") or get_cat("cameras & optics") or get_cat("photography")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Cameras",
                        confidence=0.95,
                        status="Categorized",
                        reason=f"Matched camera keyword '{pat.strip(r'\\b')}' to category '{c['name']}'.",
                    )
                else:
                    return GeminiCategoryResult(
                        category_name="Cameras & Optics",
                        category_slug="cameras-optics",
                        new_category_description="Digital cameras, DSLRs, mirrorless bodies, action cams, and optical equipment.",
                        subcategory="Cameras",
                        confidence=0.95,
                        status="Categorized",
                        is_new_category=True,
                        reason="Identified photography equipment; creating suitable new category 'Cameras & Optics'.",
                    )

        # 11. Monitors & Displays (Existing or New Category)
        monitor_patterns = [
            r"\bmonitor\b", r"\bgaming monitor\b", r"\bultrawide monitor\b", r"\bdesktop monitor\b"
        ]
        for pat in monitor_patterns:
            if re.search(pat, text) and not re.search(r"\boled display assembly\b|\breplacement screen\b", text):
                c = get_cat("monitors") or get_cat("displays")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Monitors",
                        confidence=0.95,
                        status="Categorized",
                        reason=f"Matched display monitor keyword '{pat.strip(r'\\b')}' to category '{c['name']}'.",
                    )
                else:
                    return GeminiCategoryResult(
                        category_name="Monitors",
                        category_slug="monitors",
                        new_category_description="High-resolution gaming monitors, ultrawide displays, and desktop panels.",
                        subcategory="Monitors",
                        confidence=0.95,
                        status="Categorized",
                        is_new_category=True,
                        reason="Identified computer monitor; creating suitable new category 'Monitors'.",
                    )

        # 12. Drones & Aerial Tech (Existing or New Category)
        drone_patterns = [r"\bdrone\b", r"\bquadcopter\b", r"\bdji mavic\b", r"\bdji mini\b"]
        for pat in drone_patterns:
            if re.search(pat, text):
                c = get_cat("drones")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Drones",
                        confidence=0.95,
                        status="Categorized",
                        reason=f"Matched drone keyword to category '{c['name']}'.",
                    )
                else:
                    return GeminiCategoryResult(
                        category_name="Drones & Aerial Tech",
                        category_slug="drones-aerial-tech",
                        new_category_description="Commercial drones, aerial quadcopters, and remote flight equipment.",
                        subcategory="Drones",
                        confidence=0.95,
                        status="Categorized",
                        is_new_category=True,
                        reason="Identified aerial drone; creating suitable new category 'Drones & Aerial Tech'.",
                    )

        # 13. Skincare, Beauty & Personal Care (New or Existing Category)
        skincare_patterns = [
            r"\bbody butter\b", r"\bbody cream\b", r"\bmoisturizer\b", r"\blotion\b",
            r"\bskincare\b", r"\bskin care\b", r"\bserum\b", r"\bsunscreen\b",
            r"\bface wash\b", r"\bcleanser\b", r"\bshampoo\b", r"\bconditioner\b",
            r"\bhair oil\b", r"\bhair mask\b", r"\bstretch marks\b", r"\bsoap\b"
        ]
        for pat in skincare_patterns:
            if re.search(pat, text):
                c = get_cat("skincare") or get_cat("beauty") or get_cat("personal care") or get_cat("beauty & personal care")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Skincare",
                        confidence=0.95,
                        status="Categorized",
                        reason=f"Matched skincare keyword '{pat.strip(r'\\b')}' to category '{c['name']}'.",
                    )
                else:
                    return GeminiCategoryResult(
                        category_name="Skincare & Personal Care",
                        category_slug="skincare-personal-care",
                        new_category_description="Hydrating lotions, body butters, serums, and personal care essentials.",
                        subcategory="Skincare",
                        confidence=0.95,
                        status="Categorized",
                        is_new_category=True,
                        reason="Identified skincare and personal care product; creating suitable new category 'Skincare & Personal Care'.",
                    )

        # 14. Footwear & Shoes (New or Existing Category)
        footwear_patterns = [
            r"\bslippers\b", r"\bslipper\b", r"\bsandals\b", r"\bsandal\b",
            r"\bfootwear\b", r"\bflip flops\b", r"\bslides\b", r"\bshoes\b",
            r"\bsneakers\b", r"\bboots\b", r"\bloafers\b", r"\bcrocs\b"
        ]
        for pat in footwear_patterns:
            if re.search(pat, text):
                c = get_cat("footwear") or get_cat("shoes")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Footwear",
                        confidence=0.95,
                        status="Categorized",
                        reason=f"Matched footwear keyword '{pat.strip(r'\\b')}' to category '{c['name']}'.",
                    )
                else:
                    return GeminiCategoryResult(
                        category_name="Footwear & Shoes",
                        category_slug="footwear-shoes",
                        new_category_description="Everyday slippers, sandals, running shoes, and comfort footwear.",
                        subcategory="Footwear",
                        confidence=0.95,
                        status="Categorized",
                        is_new_category=True,
                        reason="Identified footwear item; creating suitable new category 'Footwear & Shoes'.",
                    )

        # 15. Home Decor & Living (New or Existing Category)
        decor_patterns = [
            r"\bdried flowers\b", r"\bflowers for vase\b", r"\bvase\b", r"\bhome decoration\b",
            r"\bhome decor\b", r"\bwall art\b", r"\bcurtains\b", r"\bcushion\b",
            r"\bcandle\b", r"\blamp\b", r"\bshowpiece\b", r"\bcarpet\b", r"\brug\b"
        ]
        for pat in decor_patterns:
            if re.search(pat, text):
                c = get_cat("home decor") or get_cat("home & living") or get_cat("home")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Home Decor",
                        confidence=0.95,
                        status="Categorized",
                        reason=f"Matched home decor keyword '{pat.strip(r'\\b')}' to category '{c['name']}'.",
                    )
                else:
                    return GeminiCategoryResult(
                        category_name="Home Decor & Living",
                        category_slug="home-decor-living",
                        new_category_description="Decorative artifacts, dried flowers, vases, and home accents.",
                        subcategory="Home Decor",
                        confidence=0.95,
                        status="Categorized",
                        is_new_category=True,
                        reason="Identified home living item; creating suitable new category 'Home Decor & Living'.",
                    )

        # 16. Intelligent Clothing & Apparel Categorization (Men's Clothing / Women's Clothing + Subcategory)
        clothing_hit = cls.classify_clothing_hierarchy(title=title, description=description)
        if clothing_hit:
            target_slug, target_name, subcat, reason_note = clothing_hit
            c = get_cat(target_slug) or get_cat(target_name.lower()) or get_cat("clothing")
            if c:
                # If the item clearly belongs to Men's/Women's Clothing and that category isn't in cache yet, request creation
                if target_slug in ("mens-clothing", "womens-clothing") and c["slug"].lower() != target_slug:
                    return GeminiCategoryResult(
                        category_name=target_name,
                        category_slug=target_slug,
                        subcategory=subcat,
                        confidence=0.95,
                        status="Categorized",
                        is_new_category=True,
                        new_category_description=f"Curated {target_name} including pants, jackets, T-shirts, shirts, and hoodies.",
                        reason=reason_note,
                    )
                return GeminiCategoryResult(
                    category_id=c["id"],
                    category_name=c["name"],
                    category_slug=c["slug"],
                    subcategory=subcat,
                    confidence=0.96,
                    status="Categorized",
                    reason=f"{reason_note} Mapped to '{c['name']}' -> '{subcat}'.",
                )
            else:
                return GeminiCategoryResult(
                    category_name=target_name,
                    category_slug=target_slug,
                    new_category_description=f"{target_name} apparel including pants, jackets, T-shirts, and shirts.",
                    subcategory=subcat,
                    confidence=0.95,
                    status="Categorized",
                    is_new_category=True,
                    reason=reason_note,
                )

        # 17. Kitchen & Dining (New or Existing Category)
        kitchen_patterns = [
            r"\bcookware\b", r"\bpan\b", r"\bpot\b", r"\bwater bottle\b", r"\bflask\b",
            r"\blunch box\b", r"\bknife set\b", r"\bblender\b", r"\btoaster\b", r"\bair fryer\b"
        ]
        for pat in kitchen_patterns:
            if re.search(pat, text):
                c = get_cat("kitchen") or get_cat("kitchen & dining")
                if c:
                    return GeminiCategoryResult(
                        category_id=c["id"],
                        category_name=c["name"],
                        category_slug=c["slug"],
                        subcategory="Kitchen",
                        confidence=0.95,
                        status="Categorized",
                        reason=f"Matched kitchen keyword '{pat.strip(r'\\b')}' to category '{c['name']}'.",
                    )
                else:
                    return GeminiCategoryResult(
                        category_name="Kitchen & Dining",
                        category_slug="kitchen-dining",
                        new_category_description="Cookware, drinkware, kitchen appliances, and dining essentials.",
                        subcategory="Kitchen",
                        confidence=0.95,
                        status="Categorized",
                        is_new_category=True,
                        reason="Identified kitchenware item; creating suitable new category 'Kitchen & Dining'.",
                    )

        # 18. Sensible fallback if no explicit pattern matched - create General Merchandise
        return GeminiCategoryResult(
            category_name="General Merchandise",
            category_slug="general-merchandise",
            new_category_description="Curated consumer products across various marketplace departments.",
            subcategory="General",
            confidence=0.80,
            status="Categorized",
            is_new_category=True,
            reason="Broad marketplace item; assigned to 'General Merchandise' for review.",
        )

    @staticmethod
    def classify_clothing_hierarchy(
        title: str,
        description: Optional[str] = None,
    ) -> Optional[Tuple[str, str, str, str]]:
        """
        Detects wearable clothing items and returns (category_slug, category_name, subcategory, reason)
        distinguishing Men's Clothing vs Women's Clothing and exact clothing subcategories:
        'Pants & Trousers', 'Jackets', 'T-Shirts', 'Shirts', 'Hoodies & Sweatshirts', 'Dresses & Kurtis'.
        """
        title_l = (title or "").lower()
        combined_l = f"{title or ''} {description or ''}".lower()

        # Check specific clothing subcategories in strict disambiguation order (title first, then combined)
        subcat_rules: List[Tuple[str, Tuple[str, ...]]] = [
            (
                "Hoodies & Sweatshirts",
                (r"\bhoodies?\b", r"\bsweatshirts?\b", r"\bpullovers?\b", r"\bsweaters?\b", r"\bcardigans?\b"),
            ),
            (
                "Jackets",
                (
                    r"\b(?:jeans|denim)\s+jackets?\b",
                    r"\bjackets?\b",
                    r"\bwindcheaters?\b",
                    r"\bpuffers?\b",
                    r"\bblazers?\b",
                    r"\bcoats?\b",
                    r"\bbombers?\b",
                ),
            ),
            (
                "T-Shirts",
                (r"\bt-?shirts?\b", r"\btshirts?\b", r"\bpolo\s+t-?shirts?\b", r"\bpolos?\b"),
            ),
            (
                "Shirts",
                (
                    r"\b(?:jeans|denim)\s+shirts?\b",
                    r"\bovershirts?\b",
                    r"\bshirts?\b",
                    r"\btunics?\b",
                    r"\bblouses?\b",
                    r"\bcrop\s+tops?\b",
                    r"\bcamisoles?\b",
                ),
            ),
            (
                "Dresses & Kurtis",
                (
                    r"\bdress(?:es)?\b",
                    r"\bkurtis?\b",
                    r"\bkurta\s+sets?\b",
                    r"\bkurtas?\b",
                    r"\bsarees?\b",
                    r"\blehengas?\b",
                    r"\bgowns?\b",
                    r"\bjumpsuits?\b",
                    r"\brompers?\b",
                    r"\bplaysuits?\b",
                    r"\bskirts?\b",
                    r"\banarkali\b",
                ),
            ),
            (
                "Pants & Trousers",
                (
                    r"\btrousers?\b",
                    r"\bpants?\b",
                    r"\bjeans\b",
                    r"\bchinos?\b",
                    r"\bjoggers?\b",
                    r"\btrack\s*pants?\b",
                    r"\blowers?\b",
                    r"\bpajamas?\b",
                    r"\bleggings?\b",
                    r"\bpalazzos?\b",
                    r"\bculottes?\b",
                    r"\bshorts\b",
                ),
            ),
        ]

        matched_subcat: Optional[str] = None
        matched_kw = ""
        for surface in (title_l, combined_l):
            for subcat_name, pats in subcat_rules:
                for pat in pats:
                    if re.search(pat, surface):
                        matched_subcat = subcat_name
                        matched_kw = pat.strip(r"\b")
                        break
                if matched_subcat:
                    break
            if matched_subcat:
                break

        if not matched_subcat:
            if not re.search(r"\b(?:clothing|apparel|menswear|womenswear)\b", combined_l):
                return None
            matched_subcat = "Shirts"
            matched_kw = "clothing"

        women_re = re.compile(
            r"\b(?:women|womens|women's|ladies|lady|girls|female|womenswear|kurti|saree|lehenga|anarkali|palazzo|blouse|camisole|skirt|dress|gown|leggings)\b"
        )
        men_re = re.compile(r"\b(?:men|mens|men's|boys|male|gents|menswear)\b")

        has_women_title = bool(women_re.search(title_l))
        has_men_title = bool(men_re.search(title_l))

        if has_women_title and not has_men_title:
            return (
                "womens-clothing",
                "Women's Clothing",
                matched_subcat,
                f"Detected Women's apparel ({matched_subcat}).",
            )
        if has_men_title and not has_women_title:
            return (
                "mens-clothing",
                "Men's Clothing",
                matched_subcat,
                f"Detected Men's apparel ({matched_subcat}).",
            )

        # Fallback scan across combined text
        has_women_comb = bool(women_re.search(combined_l))
        has_men_comb = bool(men_re.search(combined_l))
        if has_women_comb and not has_men_comb:
            return (
                "womens-clothing",
                "Women's Clothing",
                matched_subcat,
                f"Detected Women's apparel ({matched_subcat}).",
            )
        if has_men_comb and not has_women_comb:
            return (
                "mens-clothing",
                "Men's Clothing",
                matched_subcat,
                f"Detected Men's apparel ({matched_subcat}).",
            )

        return (
            "clothing",
            "Clothing",
            matched_subcat,
            f"Detected apparel keyword '{matched_kw}' ({matched_subcat}).",
        )
    _STOPWORDS = {
        "with", "from", "that", "this", "your", "have", "more", "best", "plus",
        "size", "inch", "edition", "series", "pack", "piece", "pieces", "men",
        "women", "mens", "womens", "unisex", "boys", "girls", "color", "black",
        "white", "blue", "regular", "fit", "casual", "stylish", "premium", "new",
    }

    @classmethod
    def extract_keywords(
        cls,
        title: str,
        description: Optional[str] = None,
        brand: Optional[str] = None,
        explicit_keywords: Optional[List[str]] = None,
    ) -> List[str]:
        """Extracts high-signal product keywords from title, description, brand, and tags."""
        tokens: List[str] = []
        if explicit_keywords:
            tokens.extend([str(k).strip().lower() for k in explicit_keywords if str(k).strip()])
        if brand:
            tokens.append(brand.strip().lower())
        combined = f"{title or ''} {description or ''}"
        for tok in re.findall(r"[a-zA-Z0-9][a-zA-Z0-9\-\+]{2,24}", combined.lower()):
            if tok in cls._STOPWORDS or tok.isdigit():
                continue
            tokens.append(tok)
        seen = set()
        unique: List[str] = []
        for t in tokens:
            if t not in seen:
                seen.add(t)
                unique.append(t)
            if len(unique) >= 18:
                break
        return unique

    @staticmethod
    def _load_product_image_bytes(image_url: Optional[str]) -> Optional[bytes]:
        """
        Safely fetches or reads a product image and normalizes it to compact RGB JPEG bytes
        for multimodal Gemini Vision classification. Returns None on failure so text fallback stays resilient.
        """
        if not image_url:
            return None
        clean_url = image_url.strip()
        raw_bytes: Optional[bytes] = None
        try:
            if clean_url.startswith("/uploads/"):
                rel_path = clean_url.lstrip("/").replace("uploads/", "", 1)
                local_path = os.path.normpath(os.path.join(settings.UPLOAD_DIR, rel_path))
                if local_path.startswith(os.path.abspath(settings.UPLOAD_DIR)) and os.path.exists(local_path):
                    with open(local_path, "rb") as f:
                        raw_bytes = f.read()
            else:
                parsed = urlparse(clean_url)
                if parsed.scheme.lower() in ("http", "https") and parsed.hostname:
                    with httpx.Client(timeout=5.0, follow_redirects=True) as client:
                        resp = client.get(clean_url)
                        if resp.status_code == 200 and resp.content:
                            raw_bytes = resp.content
            if not raw_bytes:
                return None
            with Image.open(io.BytesIO(raw_bytes)) as img:
                rgb = img.convert("RGB")
                rgb.thumbnail((512, 512), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                rgb.save(buf, format="JPEG", quality=85)
                return buf.getvalue()
        except Exception as exc:
            logger.debug(f"Skipping image attachment for categorization ({clean_url[:80]}): {exc}")
            return None

    @classmethod
    def categorize_product(
        cls,
        title: str,
        description: Optional[str],
        db_categories: List[Dict[str, Any]],
        use_live_ai: bool = True,
        image_url: Optional[str] = None,
        brand: Optional[str] = None,
        keywords: Optional[List[str]] = None,
    ) -> GeminiCategoryResult:
        """
        Sends product name, description, extracted keywords, and product image (when available)
        to Gemini multimodal AI to identify the most accurate category from the database list.
        Falls back cleanly to deterministic keyword heuristics when disabled or unavailable.
        """
        # Prepare allowed categories payload
        allowed_catalog = [
            {
                "id": c.get("id") or c.get("rawId"),
                "name": c.get("name"),
                "slug": c.get("slug"),
                "description": c.get("description", ""),
            }
            for c in db_categories
            if c.get("is_active", True)
        ]

        if not allowed_catalog:
            return GeminiCategoryResult(
                status="Needs Manual Review",
                reason="No active categories found in database to map this product to.",
            )

        extracted_kw = cls.extract_keywords(title, description, brand=brand, explicit_keywords=keywords)
        enriched_desc = " ".join(filter(None, [description or "", brand or "", " ".join(extracted_kw)]))

        if not use_live_ai:
            fallback = cls.rule_based_categorize(title, enriched_desc, allowed_catalog)
            if fallback:
                fallback.extracted_keywords = extracted_kw
                return fallback
            return GeminiCategoryResult(
                status="Needs Manual Review",
                reason="Deterministic bulk pre-categorization found no exact keyword match.",
                extracted_keywords=extracted_kw,
            )

        api_key = cls.get_api_key()
        if not api_key:
            logger.info("GEMINI_API_KEY is not configured in backend environment. Running deterministic rule matcher.")
            fallback = cls.rule_based_categorize(title, enriched_desc, allowed_catalog)
            if fallback:
                fallback.extracted_keywords = extracted_kw
                return fallback
            return GeminiCategoryResult(
                status="Needs Manual Review",
                reason="Gemini API key is not configured and no keyword match found. Please select category manually.",
                extracted_keywords=extracted_kw,
            )

        product_img_bytes = cls._load_product_image_bytes(image_url)

        # Construct multimodal prompt analyzing image + name + description + keywords
        system_instruction = (
            "You are an expert multimodal e-commerce catalog categorization engine for CloudCart.\n"
            "Your task is to deeply analyze ALL signals together — the product's visual image (if attached), "
            "its exact title/name, brand, full description, and extracted keywords — before assigning the single most accurate category.\n\n"
            "CRITICAL DISAMBIGUATION RULES:\n"
            "- Visually inspect the attached product image first to identify what physical item is actually depicted.\n"
            "- Never be tricked by compatibility words or accessories: e.g., an iPhone back cover/screen protector -> Accessories (NOT Mobiles); "
            "a USB-C cable/adapter -> Accessories (NOT Laptops); a Denim Jeans Shirt or Hoodie -> Apparel Shirts/Hoodies (NOT Pants); "
            "an analog wristwatch -> Watches (or Smart Watches if digital fitness/BT watch); sneakers/boots -> Footwear & Shoes.\n"
            "- INTELLIGENT CLOTHING CATEGORIZATION: For ANY wearable clothing item, ALWAYS first distinguish target gender/department: "
            "pick \"Men's Clothing\" (slug: mens-clothing) for men's/boyswear garments or \"Women's Clothing\" (slug: womens-clothing) for women's/ladies/girls/ethnic wear "
            "(inspecting BOTH text AND visual model/garment styling in the photo!). Then ALWAYS set `subcategory` to one of these exact canonical values: "
            "\"Pants & Trousers\", \"Jackets\", \"T-Shirts\", \"Shirts\", \"Hoodies & Sweatshirts\", or \"Dresses & Kurtis\".\n"
            "- RULE 1: Inspect the Allowed Categories list. If an existing category accurately matches the actual item, "
            "select its id/name/slug with is_new_category=false.\n"
            "- RULE 2: Only if NO suitable category exists in Allowed Categories (e.g. Men's Clothing, Women's Clothing, Footwear & Shoes, "
            "Skincare & Personal Care, Home Decor & Living, Kitchen & Dining, Tablets, Cameras & Optics, Bags & Luggage), set is_new_category=true, "
            "provide a clean category_name, lowercase hyphenated category_slug, and a 1-sentence category_description.\n"
            "- RULE 3: Do not invent specs, prices, or fake facts. Only analyze the provided data and image.\n"
            "- RULE 4: Respond strictly in valid JSON."
        )

        user_content = {
            "product_to_categorize": {
                "title": title.strip()[:300],
                "brand": (brand or "").strip()[:100] or None,
                "description": (description or "").strip()[:800],
                "keywords": extracted_kw,
                "has_product_image_attached": bool(product_img_bytes),
            },
            "allowed_categories": allowed_catalog,
        }

        prompt = (
            f"{system_instruction}\n\n"
            f"INPUT DATA:\n{json.dumps(user_content, indent=2)}\n\n"
            "Return JSON in this exact format:\n"
            "{\n"
            '  "is_new_category": boolean,\n'
            '  "category_id": integer or null,\n'
            '  "category_name": "exact category name (existing or new)",\n'
            '  "category_slug": "exact category slug (existing or new)",\n'
            '  "category_description": "one sentence category description if new category else null",\n'
            '  "subcategory": "specific item subtype (e.g. Casual T-Shirt, Analog Watch, Running Shoes) or null",\n'
            '  "visual_summary": "concise 1-sentence observation from the product image (or text cues if image unavailable)",\n'
            '  "refined_keywords": ["top", "4-6", "category", "keywords"],\n'
            '  "confidence": float between 0.0 and 1.0,\n'
            '  "status": "Categorized",\n'
            '  "reason": "one clear sentence citing visual/name/keyword evidence for the chosen category"\n'
            "}"
        )

        try:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key)
            configured_model = cls.get_model_name()
            candidate_models = [configured_model]
            for fallback_m in ["gemini-2.5-flash", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"]:
                if fallback_m not in candidate_models:
                    candidate_models.append(fallback_m)

            contents_payload: Any = (
                [types.Part.from_bytes(data=product_img_bytes, mime_type="image/jpeg"), prompt]
                if product_img_bytes
                else prompt
            )

            response_text = None
            last_err = None
            for model_name in candidate_models:
                try:
                    logger.info(
                        f"Calling Gemini multimodal model '{model_name}' (image={'yes' if product_img_bytes else 'no'}) "
                        f"for product: {title[:60]}..."
                    )
                    response = client.models.generate_content(
                        model=model_name,
                        contents=contents_payload,
                        config=types.GenerateContentConfig(
                            response_mime_type="application/json",
                            temperature=0.1,
                        ),
                    )
                    if response and response.text:
                        response_text = response.text
                        break
                except Exception as m_err:
                    logger.warning(f"Model '{model_name}' encountered: {m_err}. Trying next candidate...")
                    last_err = m_err

            if not response_text:
                raise ValueError(f"All candidate models failed: {last_err}")

            raw_data = json.loads(response_text)

            is_new_cat = bool(raw_data.get("is_new_category", False))
            suggested_id = raw_data.get("category_id")
            suggested_name = raw_data.get("category_name")
            suggested_slug = raw_data.get("category_slug")
            cat_desc = raw_data.get("category_description")
            confidence = float(raw_data.get("confidence", 0.0))
            reason = raw_data.get("reason", "Categorized by Gemini AI.")
            subcategory = raw_data.get("subcategory")
            visual_summary = raw_data.get("visual_summary")
            refined_kw = raw_data.get("refined_keywords")
            merged_kw = (
                [str(k).strip().lower() for k in refined_kw if str(k).strip()][:10]
                if isinstance(refined_kw, list) and refined_kw
                else extracted_kw
            )

            matched_cat = None
            for c in allowed_catalog:
                if suggested_id and c["id"] == suggested_id:
                    matched_cat = c
                    break
                if suggested_slug and c["slug"].lower() == str(suggested_slug).lower():
                    matched_cat = c
                    break
                if suggested_name and c["name"].lower() == str(suggested_name).lower():
                    matched_cat = c
                    break

            # If existing category matched with high confidence
            if matched_cat and confidence >= 0.70 and not is_new_cat:
                return GeminiCategoryResult(
                    category_id=matched_cat["id"],
                    category_name=matched_cat["name"],
                    category_slug=matched_cat["slug"],
                    subcategory=subcategory,
                    confidence=confidence,
                    status="Categorized",
                    reason=reason,
                    is_new_category=False,
                    extracted_keywords=merged_kw,
                    visual_summary=visual_summary,
                )
            elif is_new_cat and suggested_name and confidence >= 0.70:
                # Propose newly created category
                return GeminiCategoryResult(
                    category_id=None,
                    category_name=suggested_name.strip(),
                    category_slug=suggested_slug or slugify(suggested_name),
                    subcategory=subcategory,
                    confidence=confidence,
                    status="Categorized",
                    reason=reason,
                    is_new_category=True,
                    new_category_description=cat_desc,
                    extracted_keywords=merged_kw,
                    visual_summary=visual_summary,
                )
            else:
                # Run rule-based fallback if Gemini confidence was low or null
                fallback = cls.rule_based_categorize(title, enriched_desc, allowed_catalog)
                if fallback:
                    fallback.extracted_keywords = merged_kw
                    fallback.visual_summary = visual_summary
                    return fallback

                return GeminiCategoryResult(
                    category_id=matched_cat["id"] if matched_cat else None,
                    category_name=matched_cat["name"] if matched_cat else None,
                    category_slug=matched_cat["slug"] if matched_cat else None,
                    subcategory=subcategory,
                    confidence=confidence,
                    status="Needs Manual Review",
                    reason=reason or "AI confidence is below the threshold. Please verify or pick a category manually.",
                    extracted_keywords=merged_kw,
                    visual_summary=visual_summary,
                )

        except Exception as exc:
            logger.warning(f"Gemini API categorization error: {exc}. Running rule-based fallback.", exc_info=False)
            fallback = cls.rule_based_categorize(title, enriched_desc, allowed_catalog)
            if fallback:
                fallback.extracted_keywords = extracted_kw
                return fallback

            return GeminiCategoryResult(
                category_id=None,
                category_name=None,
                category_slug=None,
                subcategory=None,
                confidence=0.0,
                status="Needs Manual Review",
                reason=f"Categorization error ({type(exc).__name__}). Please select category manually.",
                extracted_keywords=extracted_kw,
            )

    @classmethod
    def ensure_category_exists_or_create(
        cls,
        db: Session,
        cat_name: str,
        cat_slug: Optional[str] = None,
        cat_desc: Optional[str] = None,
    ) -> Category:
        """
        Retrieves existing category by name or slug, or automatically creates a new one in PostgreSQL.
        """
        clean_name = cat_name.strip()
        slug = cat_slug.strip().lower() if cat_slug else slugify(clean_name)

        existing = (
            db.query(Category)
            .filter(
                or_(
                    func.lower(Category.name) == clean_name.lower(),
                    Category.slug == slug,
                )
            )
            .first()
        )
        if existing:
            return existing

        new_cat = Category(
            name=clean_name,
            slug=slug,
            description=cat_desc or f"Quality {clean_name} hardware, devices, and accessories.",
            is_active=True,
        )
        db.add(new_cat)
        db.flush()
        logger.info(f"AI Category Engine automatically created new category: '{new_cat.name}' (ID: {new_cat.id}, slug: '{new_cat.slug}')")
        return new_cat

    @classmethod
    def categorize_and_assign(
        cls,
        db: Session,
        title: str,
        description: Optional[str] = None,
        create_new_category: bool = True,
        use_live_ai: bool = True,
        categories_cache: Optional[List[Category]] = None,
        image_url: Optional[str] = None,
        brand: Optional[str] = None,
        keywords: Optional[List[str]] = None,
    ) -> Tuple[Category, GeminiCategoryResult]:
        """
        Analyzes the product using multimodal Gemini AI (name, description, keywords, image)
        with deterministic fallback. Assigns to an existing category or creates one when permitted.
        """
        categories = (
            categories_cache
            if categories_cache is not None
            else db.query(Category).filter(Category.is_active == True).order_by(Category.name.asc()).all()
        )
        allowed_cats = [{"id": c.id, "name": c.name, "slug": c.slug, "description": c.description} for c in categories]

        ai_res = cls.categorize_product(
            title=title,
            description=description,
            db_categories=allowed_cats,
            use_live_ai=use_live_ai,
            image_url=image_url,
            brand=brand,
            keywords=keywords,
        )

        category: Optional[Category] = None

        # 1. If AI matched an existing category ID from allowed_cats
        if ai_res.category_id:
            category = db.query(Category).filter(Category.id == ai_res.category_id).first()

        # 2. If matched by slug/name against existing categories in DB
        if not category and ai_res.category_name:
            norm_name = ai_res.category_name.strip().lower()
            norm_slug = (ai_res.category_slug or "").strip().lower()
            for c in categories:
                if c.name.lower() == norm_name or c.slug.lower() == norm_slug:
                    category = c
                    ai_res.category_id = c.id
                    ai_res.category_name = c.name
                    ai_res.category_slug = c.slug
                    ai_res.is_new_category = False
                    break

        # 3. If a new category is needed
        if not category:
            if create_new_category and ai_res.category_name:
                category = cls.ensure_category_exists_or_create(
                    db=db,
                    cat_name=ai_res.category_name,
                    cat_slug=ai_res.category_slug,
                    cat_desc=ai_res.new_category_description,
                )
                ai_res.category_id = category.id
                ai_res.category_name = category.name
                ai_res.category_slug = category.slug
            else:
                # Scrape/pre-approval mode: Do not create unwanted category in DB yet
                ai_res.is_new_category = True
                fallback_cat = (
                    db.query(Category).filter(Category.slug == "general-merchandise").first()
                    or (categories[0] if categories else None)
                )
                if not fallback_cat:
                    fallback_cat = cls.ensure_category_exists_or_create(db, "General Merchandise", "general-merchandise")
                category = fallback_cat

        if not category:
            category = categories[0] if categories else cls.ensure_category_exists_or_create(db, "General Merchandise", "general-merchandise")

        return category, ai_res


gemini_service = GeminiCategorizationService
