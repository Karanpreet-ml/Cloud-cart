"""
Fashion, Footwear & Accessories Classifier for Virtual Try-On Eligibility.
Supports complete men's and women's outfits for Virtual Try-On:
- Clothing: T-shirts, shirts, hoodies, jackets, jeans, trousers, dresses, female outfits,
  kurtis, kurtas, and other wearable apparel (upper_body, lower_body, full_body).
- Footwear & Accessories: Shoes & sneakers (footwear), watches (watches), jewellery (jewellery),
  handbags & backpacks (bags), and belts, sunglasses & fashion accessories (accessories).
"""
from dataclasses import dataclass
import re
from typing import Optional

from app.models.product import Product


@dataclass
class GarmentEligibility:
    eligible: bool
    garment_type: Optional[str]  # upper_body, lower_body, full_body, footwear, watches, jewellery, bags, accessories
    garment_label: Optional[str]  # Human label e.g. T-Shirt, Kurti, Dress, Sneakers, Watch, Handbag
    photo_requirements: list[str]
    reason: str


CLOTHING_GARMENT_TYPES = frozenset({"upper_body", "lower_body", "full_body"})

NON_CLOTHING_EXCLUSIONS = (
    "cleaning cloth",
    "microfiber",
    "kitchen towel",
    "dishcloth",
    "dish cloth",
    "body tape",
    "dress tape",
    "double sided tape",
    "lint remover",
    "storage box",
    "cloth organizer",
    "pillowcase",
    "lip & cheek",
    "smartphone",
    "iphone",
    "laptop",
    "macbook",
    "headphone",
    "earbud",
    "charger",
    "adapter",
    "usb cable",
    "charging cable",
    "screen protector",
    "tempered glass",
    "mouse",
    "keyboard",
    "playstation",
    "voice recorder",
    "mosquito",
    "warranty",
)

UPPER_BODY_COMPOUND_PATTERNS = [
    (r"\b(?:jeans|denim)\s+shirts?\b", "Shirt"),
    (r"\b(?:jeans|denim)\s+jackets?\b", "Jacket"),
    (r"\bdenim\s+overshirts?\b", "Shirt"),
    (r"\bkurti\s*(?:&|and|with)\s*(?:palazzo|pant|dupatta|sharara)\b", "Kurti Set"),
]

UPPER_BODY_PATTERNS = [
    (r"\bt-?shirt\b", "T-Shirt"),
    (r"\bhoodie\b", "Hoodie"),
    (r"\bsweatshirt\b", "Sweatshirt"),
    (r"\bjacket\b", "Jacket"),
    (r"\bwindcheater\b", "Jacket"),
    (r"\bshirt\b", "Shirt"),
    (r"\bblazer\b", "Blazer"),
    (r"\bcoat\b", "Coat"),
    (r"\bsweater\b", "Sweater"),
    (r"\bcardigan\b", "Cardigan"),
    (r"\bpullover\b", "Pullover"),
    (r"\bpolo\b", "Polo Shirt"),
    (r"\bkurti\b", "Kurti"),
    (r"\bkurta\b", "Kurta"),
    (r"\btunic\b", "Tunic"),
    (r"\bblouse\b", "Blouse"),
    (r"\bcrop\s+top\b", "Crop Top"),
    (r"\bcamisole\b", "Camisole"),
    (r"\btop\b", "Top"),
]

LOWER_BODY_PATTERNS = [
    (r"\bjeans\b", "Jeans"),
    (r"\bpants?\b", "Pants"),
    (r"\btrousers?\b", "Trousers"),
    (r"\blowers?\b", "Lowers"),
    (r"\bjoggers?\b", "Joggers"),
    (r"\btrack\s*pants?\b", "Track Pants"),
    (r"\bpajamas?\b", "Pajamas"),
    (r"\bchinos?\b", "Chinos"),
    (r"\bpalazzo\b", "Palazzo"),
    (r"\bskirt\b", "Skirt"),
    (r"\bculottes\b", "Culottes"),
    (r"\bshorts\b", "Shorts"),
    (r"\bleggings\b", "Leggings"),
]

FULL_BODY_PATTERNS = [
    (r"\bdress\b", "Dress"),
    (r"\bplaysuit\b", "Playsuit"),
    (r"\bromper\b", "Romper"),
    (r"\bjumpsuit\b", "Jumpsuit"),
    (r"\btracksuit\b", "Tracksuit"),
    (r"\bco-?ord\s*set\b", "Co-Ord Set"),
    (r"\bkurta\s+set\b", "Kurta Set"),
    (r"\bgown\b", "Gown"),
    (r"\banarkali\b", "Anarkali"),
    (r"\blehenga\b", "Lehenga"),
    (r"\bsaree\b", "Saree"),
]

FOOTWEAR_PATTERNS = [
    (r"\bsneakers?\b", "Sneakers"),
    (r"\brunning\s+shoes?\b", "Running Shoes"),
    (r"\bloafers?\b", "Loafers"),
    (r"\bboots?\b", "Boots"),
    (r"\bheels?\b", "Heels"),
    (r"\bflats\b", "Flats"),
    (r"\bsandals?\b", "Sandals"),
    (r"\bslippers?\b", "Slippers"),
    (r"\btrainers?\b", "Trainers"),
    (r"\bshoes?\b", "Shoes"),
]

WATCH_PATTERNS = [
    (r"\bsmart\s*watch(?:es)?\b", "Smart Watch"),
    (r"\bchronograph\b", "Chronograph Watch"),
    (r"\btimepiece\b", "Watch"),
    (r"\bwatch(?:es)?\b", "Watch"),
]

JEWELLERY_PATTERNS = [
    (r"\bnecklace\b", "Necklace"),
    (r"\bearrings?\b", "Earrings"),
    (r"\bbracelets?\b", "Bracelet"),
    (r"\bbangles?\b", "Bangles"),
    (r"\bpendant\b", "Pendant"),
    (r"\bchoker\b", "Choker"),
    (r"\banklet\b", "Anklet"),
    (r"\bjewellery\b|\bjewelry\b", "Jewellery"),
    (r"\bfinger\s+ring\b|\brings?\b", "Ring"),
]

BAG_PATTERNS = [
    (r"\bhandbag\b", "Handbag"),
    (r"\bbackpack\b", "Backpack"),
    (r"\btote\s+bag\b|\btote\b", "Tote Bag"),
    (r"\bsling\s+bag\b", "Sling Bag"),
    (r"\bcrossbody\s+bag\b|\bcrossbody\b", "Crossbody Bag"),
    (r"\bclutch\b", "Clutch"),
    (r"\bsatchel\b", "Satchel"),
    (r"\bduffel\b", "Duffel Bag"),
]

ACCESSORY_PATTERNS = [
    (r"\bsunglass(?:es)?\b|\beyewear\b", "Sunglasses"),
    (r"\bleather\s+belt\b|\bbelts?\b", "Belt"),
    (r"\bwallet\b", "Wallet"),
    (r"\bscarf\b|\bstole\b|\bdupatta\b", "Scarf / Dupatta"),
    (r"\bbaseball\s+cap\b|\bcaps?\b|\bhat\b|\bbeanie\b", "Cap / Hat"),
    (r"\btie\b|\bbow\s*tie\b", "Tie"),
]

CLOTHING_CATEGORY_SLUGS = {
    "clothing",
    "fashion-apparel",
    "apparel",
    "mens-clothing",
    "womens-clothing",
    "t-shirts",
    "shirts",
    "hoodies",
    "jackets",
    "jeans",
    "pants",
    "lowers",
    "activewear",
    "winter-wear",
    "dresses",
    "kurtis-kurtas",
    "ethnic-wear",
}

FOOTWEAR_CATEGORY_SLUGS = {"footwear", "shoes", "footwear-shoes", "sneakers"}
WATCH_CATEGORY_SLUGS = {"watches", "smartwatches", "smart-watches"}
JEWELLERY_CATEGORY_SLUGS = {"jewellery", "jewelry"}
BAG_CATEGORY_SLUGS = {"bags", "handbags", "backpacks", "handbags-backpacks"}
ACCESSORY_CATEGORY_SLUGS = {"fashion-accessories", "eyewear", "sunglasses", "belts"}


_PHOTO_REQUIREMENTS = {
    "upper_body": [
        "Upload a clear half-body (waist-up) or full-body photo",
        "Face the camera directly with both shoulders and torso clearly visible",
        "Use good lighting and avoid loose baggy outerwear blocking shoulders",
    ],
    "lower_body": [
        "Upload a clear full-body photo showing waist down to ankles",
        "Stand straight facing the camera with feet slightly apart",
        "Use bright, even lighting and avoid blurry or cropped shots",
    ],
    "full_body": [
        "Upload a clear full-body photo showing shoulders, waist, and legs",
        "Stand straight facing forward in well-lit surroundings",
        "Keep arms slightly relaxed at your sides for natural draping",
    ],
    "footwear": [
        "Upload a full-body photo with legs and footwear space visible",
        "Stand facing forward with natural stance and bright floor lighting",
        "Avoid cropped leg shots so shoe proportions render accurately",
    ],
    "watches": [
        "Upload a clear half-body or full-body front-facing photo",
        "Keep arms/wrists slightly visible in clear, natural lighting",
        "Our stylist also pairs your outfit with matching watch finishes",
    ],
    "jewellery": [
        "Upload a clear half-body portrait with shoulders and neckline visible",
        "Use even, soft lighting so jewellery tones complement your skin tone",
        "Avoid busy collars that obscure necklace or earring placement",
    ],
    "bags": [
        "Upload a clear half-body or full-body photo showing shoulders and silhouette",
        "Stand straight facing forward so bag scale matches your outfit proportions",
        "Ensure bright, balanced lighting without harsh shadows",
    ],
    "accessories": [
        "Upload a clear half-body or full-body photo facing the camera",
        "Wear fitted or casual attire so accessory styling and proportions are visible",
        "Use even lighting for accurate color harmony analysis",
    ],
}


def _match_garment_in_text(text: str) -> Optional[GarmentEligibility]:
    """Matches item type in a single text surface across apparel, footwear, and accessories."""
    for pat, label in UPPER_BODY_COMPOUND_PATTERNS:
        if re.search(pat, text):
            return GarmentEligibility(
                eligible=True,
                garment_type="upper_body",
                garment_label=label,
                photo_requirements=_PHOTO_REQUIREMENTS["upper_body"],
                reason=f"Eligible upper-body garment ({label}).",
            )

    for pat, label in LOWER_BODY_PATTERNS:
        if re.search(pat, text):
            return GarmentEligibility(
                eligible=True,
                garment_type="lower_body",
                garment_label=label,
                photo_requirements=_PHOTO_REQUIREMENTS["lower_body"],
                reason=f"Eligible lower-body garment ({label}).",
            )

    for pat, label in UPPER_BODY_PATTERNS:
        if re.search(pat, text):
            return GarmentEligibility(
                eligible=True,
                garment_type="upper_body",
                garment_label=label,
                photo_requirements=_PHOTO_REQUIREMENTS["upper_body"],
                reason=f"Eligible upper-body garment ({label}).",
            )

    for pat, label in FULL_BODY_PATTERNS:
        if re.search(pat, text):
            return GarmentEligibility(
                eligible=True,
                garment_type="full_body",
                garment_label=label,
                photo_requirements=_PHOTO_REQUIREMENTS["full_body"],
                reason=f"Eligible full-body outfit ({label}).",
            )

    for pat, label in FOOTWEAR_PATTERNS:
        if re.search(pat, text):
            return GarmentEligibility(
                eligible=True,
                garment_type="footwear",
                garment_label=label,
                photo_requirements=_PHOTO_REQUIREMENTS["footwear"],
                reason=f"Eligible footwear item ({label}).",
            )

    for pat, label in WATCH_PATTERNS:
        if re.search(pat, text):
            return GarmentEligibility(
                eligible=True,
                garment_type="watches",
                garment_label=label,
                photo_requirements=_PHOTO_REQUIREMENTS["watches"],
                reason=f"Eligible watch item ({label}).",
            )

    for pat, label in JEWELLERY_PATTERNS:
        if re.search(pat, text):
            return GarmentEligibility(
                eligible=True,
                garment_type="jewellery",
                garment_label=label,
                photo_requirements=_PHOTO_REQUIREMENTS["jewellery"],
                reason=f"Eligible jewellery piece ({label}).",
            )

    for pat, label in BAG_PATTERNS:
        if re.search(pat, text):
            return GarmentEligibility(
                eligible=True,
                garment_type="bags",
                garment_label=label,
                photo_requirements=_PHOTO_REQUIREMENTS["bags"],
                reason=f"Eligible bag / carry item ({label}).",
            )

    for pat, label in ACCESSORY_PATTERNS:
        if re.search(pat, text):
            return GarmentEligibility(
                eligible=True,
                garment_type="accessories",
                garment_label=label,
                photo_requirements=_PHOTO_REQUIREMENTS["accessories"],
                reason=f"Eligible fashion accessory ({label}).",
            )
    return None


def evaluate_clothing_eligibility(product: Product) -> GarmentEligibility:
    """
    Determines whether a CloudCart product supports Virtual Try-On across clothing,
    footwear, watches, jewellery, handbags/backpacks, and fashion accessories.
    Checks product title before combined text so rich apparel descriptions do not misclassify.
    """
    cat_name = (product.category.name if product.category else "") or ""
    cat_slug = (product.category.slug if product.category else "") or ""
    title_text = (product.name or "").lower()
    combined = f"{product.name or ''} {product.brand or ''} {cat_name} {product.description or ''}".lower()

    # 1. Explicit non-fashion / tech exclusions (phones, laptops, audio, cleaning cloths, warranties)
    for excl in NON_CLOTHING_EXCLUSIONS:
        if excl in combined:
            return GarmentEligibility(
                eligible=False,
                garment_type=None,
                garment_label=None,
                photo_requirements=[],
                reason="Virtual Try-On is available for wearable clothing, footwear, watches, jewellery, bags, and fashion accessories.",
            )

    # 2. Match patterns against title first, then full combined text
    title_match = _match_garment_in_text(title_text)
    if title_match:
        return title_match

    combined_match = _match_garment_in_text(combined)
    if combined_match:
        return combined_match

    # 3. Fallback by explicit category slug
    slug_l = cat_slug.lower()
    fallback_map = [
        (CLOTHING_CATEGORY_SLUGS, "upper_body", "Apparel"),
        (FOOTWEAR_CATEGORY_SLUGS, "footwear", "Footwear"),
        (WATCH_CATEGORY_SLUGS, "watches", "Watch"),
        (JEWELLERY_CATEGORY_SLUGS, "jewellery", "Jewellery"),
        (BAG_CATEGORY_SLUGS, "bags", "Bag"),
        (ACCESSORY_CATEGORY_SLUGS, "accessories", "Fashion Accessory"),
    ]
    for slug_set, g_type, g_label in fallback_map:
        if slug_l in slug_set:
            return GarmentEligibility(
                eligible=True,
                garment_type=g_type,
                garment_label=g_label,
                photo_requirements=_PHOTO_REQUIREMENTS[g_type],
                reason=f"Eligible item in '{cat_name}'.",
            )

    return GarmentEligibility(
        eligible=False,
        garment_type=None,
        garment_label=None,
        photo_requirements=[],
        reason="Virtual Try-On supports wearable clothing, footwear, watches, jewellery, handbags, and fashion accessories.",
    )
