"""
BeautifulSoup Amazon & Flipkart HTML Parser.
Extracts product title, product URL, external product ID (ASIN / FSN), image URL, price, brand, rating, and review count
from Amazon and Flipkart search, category, collection, and direct product detail pages.
Supports both legacy and 2026 DOM class layouts with structural / JSON-LD fallbacks.
"""
import re
import json
import logging
from decimal import Decimal, InvalidOperation
from typing import List, Dict, Any, Optional, Tuple
from urllib.parse import urljoin, urlparse
from bs4 import BeautifulSoup

logger = logging.getLogger("cloudcart.scraper.parser")


def _extract_origin(url: str, default: str) -> str:
    if not url:
        return default
    try:
        parsed = urlparse(url)
        if parsed.scheme and parsed.netloc:
            return f"{parsed.scheme}://{parsed.netloc}"
    except Exception:
        pass
    return default


def _normalize_image_url(src: str) -> str:
    if not src:
        return ""
    s = src.strip()
    if s.startswith("//"):
        s = "https:" + s
    if "image/" in s and "/128/128/" in s:
        s = s.replace("/128/128/", "/832/832/")
    return s


def _is_valid_product_image(src: str) -> bool:
    if not src:
        return False
    low = src.strip().lower()
    if low.startswith("data:"):
        return False
    if "static-assets-web.flixcart.com" in low and ("/img/" in low or "fa_" in low or "assured" in low):
        return False
    if low.endswith(".svg") or "pixel" in low or "1x1" in low or "transparent" in low:
        return False
    return True


def _extract_jsonld_product(soup: BeautifulSoup) -> Optional[Dict[str, Any]]:
    for script in soup.select('script[type="application/ld+json"]'):
        raw = script.string or script.get_text() or ""
        if not raw.strip():
            continue
        try:
            data = json.loads(raw)
        except Exception:
            continue
        candidates = data if isinstance(data, list) else [data]
        for obj in candidates:
            if isinstance(obj, dict) and str(obj.get("@type", "")).lower() == "product":
                return obj
    return None


class AmazonParser:
    """
    Parses Amazon listing and product detail HTML using BeautifulSoup.
    Extracts structured product data dictionaries with robust error handling for missing fields.
    """

    BASE_AMAZON_URL = "https://www.amazon.in"

    INVALID_TITLE_SUBSTRINGS = (
        "free delivery",
        "get it by",
        "arrives ",
        "fastest delivery",
        "limited time deal",
        "deal of the day",
        "bought in past",
        "out of 5",
        "stars",
        "sponsored",
        "more buying choices",
        "see options",
        "delivery ",
    )

    @classmethod
    def _is_valid_title(cls, text: str) -> bool:
        if not text or len(text.strip()) < 6:
            return False
        low = text.strip().lower()
        if "₹" in low or "$" in low:
            return False
        if re.match(r"^\d+%\s*off$", low):
            return False
        if any(bad in low for bad in cls.INVALID_TITLE_SUBSTRINGS):
            return False
        return True

    @classmethod
    def parse_listing_html(cls, html: str, source_url: str = "") -> List[Dict[str, Any]]:
        """
        Parses Amazon listing HTML (search results, category pages, or direct product detail pages).
        If source_url is a direct /dp/ or /gp/product/ page, extracts that target item first.
        """
        soup = BeautifulSoup(html, "html.parser")
        products: List[Dict[str, Any]] = []
        seen_asins = set()
        base_url = _extract_origin(source_url, cls.BASE_AMAZON_URL)

        is_pdp_url = bool(re.search(r"/(?:dp|gp/product)/[A-Z0-9]{10}", source_url or "", re.IGNORECASE))
        if is_pdp_url:
            single = cls.parse_single_product(soup, source_url)
            if single:
                seen_asins.add(single["source_id"])
                products.append(single)

        card_selectors = [
            'div#gridItemRoot',
            'div[id^="gridItemRoot"]',
            'div.zg-grid-general-faceout',
            'div.p13n-sc-uncoverable-faceout',
            'div[data-component-type="s-search-result"]',
            'div.s-result-item[data-asin]',
            'div.s-result-item',
            'div[data-asin]',
            'div.DealCard-module__card',
            'div[data-testid="grid-deal-container"]',
            'div.octopus-pc-item',
            'li.octopus-pc-item',
            'li.a-carousel-card',
        ]
        result_cards = soup.select(", ".join(card_selectors))
        logger.info(f"Identified {len(result_cards)} potential product cards on Amazon page.")

        for card in result_cards:
            try:
                # 1. ASIN extraction across all Amazon layouts
                asin = card.get("data-asin", "").strip()
                if not asin:
                    child_with_asin = card.select_one("[data-asin]")
                    if child_with_asin and child_with_asin.get("data-asin"):
                        asin = child_with_asin.get("data-asin").strip()
                if not asin:
                    for a in card.select("a[href*='/dp/'], a[href*='/gp/product/']"):
                        href = a.get("href", "")
                        m = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", href)
                        if m:
                            asin = m.group(1).upper()
                            break

                if not asin or len(asin) != 10 or asin in seen_asins:
                    continue

                # 2. Title extraction across all Amazon layouts
                title = ""
                title_selectors = [
                    "div[class*='p13n-sc-css-line-clamp']",
                    "div._cDEzb_p13n-sc-css-line-clamp-3_g301V",
                    "div._cDEzb_p13n-sc-css-line-clamp-4_2q2Hg",
                    "h2.a-size-medium.a-text-normal",
                    "h2.a-color-base.a-text-normal",
                    "a.a-link-normal.a-text-normal",
                    "a.s-link-style.a-text-normal",
                    "h2 a span",
                    "h2 span.a-text-normal",
                    "h2 span",
                    "h2",
                    "span.a-size-medium",
                    ".a-text-normal",
                    "a.a-link-normal span div",
                    "a.a-link-normal span",
                ]
                for sel in title_selectors:
                    elems = card.select(sel)
                    for el in elems:
                        candidate = el.get_text(strip=True)
                        candidate = re.sub(r"^#\d+\s*", "", candidate).strip()
                        if len(candidate) > len(title) and cls._is_valid_title(candidate):
                            title = candidate

                if len(title) < 6:
                    img_elem = card.select_one("img[alt]")
                    if img_elem and img_elem.get("alt"):
                        cand = re.sub(r"^#\d+\s*", "", img_elem.get("alt").strip()).strip()
                        if len(cand) > len(title) and cls._is_valid_title(cand):
                            title = cand

                if len(title) < 6:
                    for a_el in card.select("a.a-link-normal, a.s-link-style, a[href*='/dp/']"):
                        cand = re.sub(r"^#\d+\s*", "", a_el.get_text(strip=True)).strip()
                        if len(cand) > len(title) and cls._is_valid_title(cand):
                            title = cand
                            break

                if not title or not cls._is_valid_title(title):
                    continue

                title = re.sub(r"^#\d+\s*", "", title).strip()

                # 3. Product URL extraction
                link_elem = card.select_one("a[href*='/dp/'], a[href*='/gp/product/']") or card.select_one("h2 a.a-link-normal") or card.select_one("a.a-link-normal")
                raw_href = link_elem.get("href", "") if link_elem else ""
                product_url = f"{base_url}/dp/{asin}" if asin else (urljoin(base_url, raw_href.split("?")[0]) if raw_href else "")

                # 4. Image URL extraction
                img_elem = (
                    card.select_one("img.s-image")
                    or card.select_one("img._cDEzb_p13n-sc-dynamic-image_1z-ha")
                    or card.select_one("img.a-dynamic-image")
                    or card.select_one("img[data-a-dynamic-image]")
                    or card.select_one("img[src*='images-amazon'], img[src*='media-amazon']")
                    or card.select_one("img")
                )
                image_url = ""
                if img_elem:
                    image_url = _normalize_image_url(img_elem.get("src") or img_elem.get("data-src") or "")

                # 5. Price extraction
                price: Optional[Decimal] = None
                price_selectors = [
                    "span._cDEzb_p13n-sc-price_3mJ9Z",
                    "span.p13n-sc-price",
                    ".a-price .a-offscreen",
                    "span.a-color-price",
                    ".a-price-whole",
                    "span.a-price",
                    ".a-color-base",
                ]
                for sel in price_selectors:
                    p_elem = card.select_one(sel)
                    if p_elem:
                        p_val = cls._clean_price_string(p_elem.get_text(strip=True))
                        if p_val and p_val > Decimal("0"):
                            price = p_val
                            break

                if not price or price <= Decimal("0") or not image_url:
                    continue

                seen_asins.add(asin)

                # 6. Original Price / List Price (MSRP)
                original_price: Optional[Decimal] = None
                strike_elem = (
                    card.select_one(".a-text-price .a-offscreen")
                    or card.select_one("span.a-text-strike")
                    or card.select_one("span.p13n-sc-list-price")
                    or card.select_one("span.a-price[data-a-strike] .a-offscreen")
                )
                if strike_elem:
                    original_price = cls._clean_price_string(strike_elem.get_text(strip=True))

                # 7. Brand extraction
                brand = cls._extract_brand(card, title)

                # 8. Rating and Review count
                rating = Decimal("4.50")
                rating_elem = card.select_one("i.a-icon-star-small span.a-icon-alt, .a-icon-alt")
                if rating_elem:
                    match = re.search(r"([\d\.]+)\s+out of", rating_elem.get_text(strip=True))
                    if match:
                        try:
                            rating = Decimal(match.group(1)).quantize(Decimal("0.01"))
                        except (InvalidOperation, ValueError):
                            pass

                reviews_count = 0
                reviews_elem = card.select_one('span[aria-label*="ratings"], a[href*="#customerReviews"] span, span.a-size-small.a-color-secondary')
                if reviews_elem:
                    clean_reviews = re.sub(r"[^\d]", "", reviews_elem.get_text(strip=True))
                    if clean_reviews.isdigit() and len(clean_reviews) < 8:
                        reviews_count = int(clean_reviews)

                # 9. Product details extraction
                details_list = []
                for spec in card.select(".a-row.a-size-base.a-color-secondary span, .s-item-spec span, .zg-item-specs span"):
                    s_txt = spec.get_text(strip=True)
                    if len(s_txt) > 5 and "stars" not in s_txt and "₹" not in s_txt and not s_txt.startswith("#"):
                        details_list.append(s_txt)
                description = " | ".join(details_list[:5]) if details_list else title

                product_data = {
                    "source_platform": "AMAZON",
                    "source_id": asin,
                    "source_url": product_url,
                    "title": title,
                    "name": title[:200],
                    "description": description,
                    "price": price,
                    "original_price": original_price,
                    "brand": brand,
                    "image_url": image_url,
                    "rating": rating,
                    "reviews_count": reviews_count,
                    "source_metadata": {
                        "asin": asin,
                        "scraped_from": source_url,
                        "raw_title": title,
                    },
                }
                products.append(product_data)

            except Exception as exc:
                logger.warning(f"Error parsing Amazon product card: {exc}")
                continue

        if not products:
            single = cls.parse_single_product(soup, source_url)
            if single:
                logger.info(f"Successfully extracted single Amazon product: {single['source_id']}")
                products.append(single)

        logger.info(f"Successfully extracted {len(products)} valid product listings from Amazon HTML.")
        return products

    @classmethod
    def parse_single_product(cls, soup: BeautifulSoup, source_url: str = "") -> Optional[Dict[str, Any]]:
        """
        Parses an Amazon single product detail page (/dp/ASIN or /gp/product/ASIN).
        """
        base_url = _extract_origin(source_url, cls.BASE_AMAZON_URL)
        title_elem = soup.select_one("#productTitle, #title, h1#title")
        if not title_elem:
            return None

        title = title_elem.get_text(strip=True)
        if not title or len(title) < 3:
            return None

        asin = ""
        asin_match = re.search(r"/(?:dp|gp/product)/([A-Z0-9]{10})", source_url, re.IGNORECASE)
        if asin_match:
            asin = asin_match.group(1).upper()
        if not asin:
            asin_input = soup.select_one('input#ASIN, input[name="ASIN"]')
            if asin_input:
                asin = asin_input.get("value", "").strip()

        if not asin:
            body_text = str(soup)
            fallback_match = re.search(r'"asin"\s*:\s*"([A-Z0-9]{10})"', body_text, re.IGNORECASE)
            if fallback_match:
                asin = fallback_match.group(1).upper()

        if not asin:
            return None

        price: Optional[Decimal] = None
        price_selectors = [
            "#corePrice_desktop .a-price .a-offscreen",
            "#corePriceDisplay_desktop_feature_div .a-price .a-offscreen",
            "#apex_desktop .a-price .a-offscreen",
            ".a-price .a-offscreen",
            "#priceblock_ourprice",
            "#priceblock_dealprice",
            ".a-price-whole",
        ]
        for sel in price_selectors:
            p_elem = soup.select_one(sel)
            if p_elem:
                price = cls._clean_price_string(p_elem.get_text(strip=True))
                if price and price > Decimal("0"):
                    break

        if not price or price <= Decimal("0"):
            return None

        original_price: Optional[Decimal] = None
        strike_elem = soup.select_one(".a-text-price .a-offscreen, span.a-price[data-a-strike] .a-offscreen")
        if strike_elem:
            original_price = cls._clean_price_string(strike_elem.get_text(strip=True))

        img_elem = soup.select_one("#landingImage, #imgBlkFront, #main-image, img#landingImage")
        image_url = ""
        if img_elem:
            image_url = img_elem.get("src") or img_elem.get("data-old-hires") or ""
            if not image_url and img_elem.get("data-a-dynamic-image"):
                try:
                    d = json.loads(img_elem.get("data-a-dynamic-image"))
                    if d:
                        image_url = list(d.keys())[0]
                except Exception:
                    pass
        if not image_url:
            og = soup.select_one('meta[property="og:image"]')
            if og:
                image_url = og.get("content", "")
        image_url = _normalize_image_url(image_url)

        brand = cls._extract_brand(soup, title)

        rating = Decimal("4.50")
        rating_elem = soup.select_one("#acrPopover .a-icon-alt, #averageCustomerReviews .a-icon-alt")
        if rating_elem:
            r_match = re.search(r"([\d\.]+)\s+out of", rating_elem.get_text(strip=True))
            if r_match:
                try:
                    rating = Decimal(r_match.group(1)).quantize(Decimal("0.01"))
                except Exception:
                    pass

        reviews_count = 0
        rev_elem = soup.select_one("#acrCustomerReviewText")
        if rev_elem:
            rev_match = re.search(r"([\d,]+)", rev_elem.get_text(strip=True))
            if rev_match:
                try:
                    reviews_count = int(rev_match.group(1).replace(",", ""))
                except Exception:
                    pass

        product_url = f"{base_url}/dp/{asin}" if asin else source_url

        details_list = []
        for bullet in soup.select("#feature-bullets ul li span.a-list-item"):
            b_text = bullet.get_text(strip=True)
            if b_text and len(b_text) > 5 and not b_text.startswith("›"):
                details_list.append(b_text)
        description = " | ".join(details_list[:5]) if details_list else ""
        if not description:
            desc_elem = soup.select_one("#productDescription p, #productDescription")
            if desc_elem:
                description = desc_elem.get_text(strip=True)[:500]
        if not description:
            description = title

        return {
            "source_platform": "AMAZON",
            "source_id": asin,
            "source_url": product_url,
            "title": title,
            "name": title[:200],
            "description": description,
            "price": price,
            "original_price": original_price,
            "brand": brand,
            "image_url": image_url,
            "rating": rating,
            "reviews_count": reviews_count,
            "source_metadata": {
                "asin": asin,
                "scraped_from": source_url,
                "raw_title": title,
            },
        }

    @staticmethod
    def _clean_price_string(price_str: str) -> Optional[Decimal]:
        """Cleans currency symbols, commas, and whitespace into a Decimal."""
        if not price_str:
            return None
        cleaned = re.sub(r"[^\d\.]", "", price_str.strip())
        if not cleaned:
            return None
        parts = cleaned.split(".")
        if len(parts) > 2:
            cleaned = f"{parts[0]}.{parts[1]}"
        try:
            val = Decimal(cleaned).quantize(Decimal("0.01"))
            return val if val > Decimal("0") else None
        except (InvalidOperation, ValueError):
            return None

    @staticmethod
    def _extract_brand(card: Any, title: str) -> Optional[str]:
        """Infers brand from Amazon card brand subtitle, table spec, or title prefix."""
        brand_elem = (
            card.select_one("h5 .a-size-base-plus")
            or card.select_one(".s-line-clamp-1 .a-size-base-plus")
            or card.select_one("#bylineInfo")
            or card.select_one(".po-brand .a-span9")
        )
        if brand_elem:
            brand_text = brand_elem.get_text(strip=True)
            brand_text = re.sub(r"^(?:Visit the|Brand:)\s*", "", brand_text, flags=re.IGNORECASE).strip()
            if brand_text and len(brand_text) < 40:
                return brand_text

        known_brands = [
            "Apple", "Sony", "Samsung", "Dell", "HP", "Lenovo", "Asus", "Acer",
            "Logitech", "Bose", "Anker", "Sennheiser", "OnePlus", "Xiaomi", "Boat", "Noise"
        ]
        title_lower = title.lower()
        for b in known_brands:
            if title_lower.startswith(b.lower()) or f" {b.lower()} " in f" {title_lower} ":
                return b

        return None


class FlipkartParser:
    """
    Parses Flipkart search, /q/ category pages, list/grid pages, and direct /p/ product pages.
    Supports both legacy class names and current 2026 DOM class names with structural fallbacks.
    """

    BASE_FLIPKART_URL = "https://www.flipkart.com"

    _PRICE_IGNORE_RE = re.compile(r"(?:\boff\b|emi|month|cashback|exchange|delivery|\bsave\b|discount)", re.IGNORECASE)
    _TITLE_IGNORE = frozenset({
        "add to compare",
        "sponsored",
        "wishlist",
        "bestseller",
        "hot deal",
        "trending",
        "top discount of the sale",
    })

    @classmethod
    def _extract_flipkart_fsn(cls, card: Any, raw_href: str) -> str:
        fsn = (card.get("data-id") or "").strip().upper()
        if fsn:
            return fsn
        if raw_href:
            pid_match = re.search(r"pid=([A-Z0-9]{10,22})", raw_href, re.IGNORECASE)
            if pid_match:
                return pid_match.group(1).upper()
            itm_match = re.search(r"/p/(itm[a-z0-9]+)", raw_href, re.IGNORECASE)
            if itm_match:
                return itm_match.group(1).upper()
        return ""

    @classmethod
    def _extract_flipkart_title(cls, card: Any, brand: Optional[str]) -> str:
        title = ""
        title_selectors = (
            "a.atJtCj",
            "a.Qum9aC",
            "div.RG5Slk",
            "div._4rR01T",
            "div.KzDlHZ",
            "a.s1Q9rs",
            "a.wjcEIp",
            ".s1Q9rs",
            ".wjcEIp",
        )
        for sel in title_selectors:
            el = card.select_one(sel)
            if el:
                cand = (el.get("title") or el.get_text(" ", strip=True) or "").strip()
                if cand and len(cand) >= 3 and "₹" not in cand:
                    title = cand
                    break

        if not title:
            for a in card.select('a[href*="/p/"]'):
                t_attr = (a.get("title") or "").strip()
                if t_attr and len(t_attr) >= 3 and "₹" not in t_attr:
                    title = t_attr
                    break

        if not title:
            for img in card.select("img[alt]"):
                alt = (img.get("alt") or "").strip()
                if len(alt) >= 6 and "₹" not in alt and alt.lower() not in cls._TITLE_IGNORE:
                    title = alt
                    break

        if not title:
            best = ""
            for a in card.select('a[href*="/p/"]'):
                txt = re.sub(r"\s+", " ", a.get_text(" ", strip=True)).strip()
                if (
                    len(txt) >= 5
                    and "₹" not in txt
                    and not re.match(r"^\d+%\s*off$", txt, re.I)
                    and txt.lower() not in cls._TITLE_IGNORE
                    and len(txt) > len(best)
                ):
                    best = txt
            if len(best) > 220:
                best = best.split(" ₹")[0][:200].strip()
            title = best

        if not title:
            return ""

        if brand and brand.lower() not in title.lower():
            title = f"{brand} {title}"
        return title.strip()

    @classmethod
    def _extract_flipkart_image(cls, card: Any) -> str:
        preferred = (
            "img.MZeksS",
            "img.UCc1lI",
            "img._396cs4",
            "img.DByuf4",
            "img._2r_T1I",
            'img[src*="rukminim"]',
            'img[data-src*="rukminim"]',
        )
        for sel in preferred:
            for img in card.select(sel):
                src = _normalize_image_url(img.get("src") or img.get("data-src") or "")
                if _is_valid_product_image(src):
                    return src

        for img in card.select("img"):
            src = _normalize_image_url(img.get("src") or img.get("data-src") or "")
            if _is_valid_product_image(src):
                return src
        return ""

    @classmethod
    def _extract_flipkart_prices(cls, card: Any) -> Tuple[Optional[Decimal], Optional[Decimal]]:
        price: Optional[Decimal] = None
        original_price: Optional[Decimal] = None

        for sel in ("div.hZ3P6w", "div._30jeq3", "div.Nx9bqj", "div._1_WHN1", ".hl05eU"):
            el = card.select_one(sel)
            if el:
                val = AmazonParser._clean_price_string(el.get_text(strip=True))
                if val and val > Decimal("0"):
                    price = val
                    break

        for sel in ("div.kRYCnD", "div._3I9_wc", "div.yRaY8j", "div._27UcVY", "s", "del"):
            el = card.select_one(sel)
            if el:
                val = AmazonParser._clean_price_string(el.get_text(strip=True))
                if val and val > Decimal("0"):
                    original_price = val
                    break

        if not price:
            strike_texts = set()
            for sel in ("div.kRYCnD", "div._3I9_wc", "div.yRaY8j", "div._27UcVY", "s", "del"):
                for el in card.select(sel):
                    strike_texts.add(re.sub(r"\s+", " ", el.get_text(" ", strip=True)))

            found_prices: List[Decimal] = []
            for raw_tok in card.stripped_strings:
                tok = raw_tok.strip()
                if "₹" not in tok or len(tok) > 25 or cls._PRICE_IGNORE_RE.search(tok):
                    continue
                if tok in strike_texts:
                    continue
                m = re.search(r"₹\s*([\d,]+(?:\.\d{1,2})?)", tok)
                if m:
                    val = AmazonParser._clean_price_string(m.group(1))
                    if val and val > Decimal("0"):
                        found_prices.append(val)

            if found_prices:
                price = found_prices[0]
                if not original_price and len(found_prices) > 1 and found_prices[1] > price:
                    original_price = found_prices[1]

        return price, original_price

    @classmethod
    def parse_listing_html(cls, html: str, source_url: str = "") -> List[Dict[str, Any]]:
        """
        Parses search result cards, /q/ category grids, or direct single product pages from Flipkart HTML.
        Returns a list of extracted product data dictionaries.
        """
        soup = BeautifulSoup(html, "html.parser")
        products: List[Dict[str, Any]] = []
        seen_ids = set()
        base_url = _extract_origin(source_url, cls.BASE_FLIPKART_URL)

        is_pdp_url = bool(re.search(r"/p/itm|\bpid=[A-Z0-9]{10,22}", source_url or "", re.IGNORECASE))
        if is_pdp_url:
            single = cls.parse_single_product(soup, source_url)
            if single:
                seen_ids.add(single["source_id"])
                products.append(single)
                logger.info(f"Extracted primary Flipkart PDP product: {single['source_id']}")
                return products

        cards = soup.select(
            "div[data-id], div._1AtVbE div._2kHMtA, div._1AtVbE div._1xHGtK, div.cPHDOP div._2kHMtA, div.cPHDOP div._75nlfW"
        )
        if not cards:
            cards = soup.select("div[data-id]")

        # Generic structural fallback for Flipkart collection / deal pages without div[data-id]
        if not cards:
            seen_containers = set()
            fallback_cards = []
            for a in soup.select('a[href*="/p/"]'):
                container = a.find_parent(lambda tag: tag.name in ("div", "li", "article") and tag.find("img") and "₹" in tag.get_text())
                if container and id(container) not in seen_containers:
                    seen_containers.add(id(container))
                    fallback_cards.append(container)
            cards = fallback_cards

        logger.info(f"Identified {len(cards)} potential Flipkart product cards on listing page.")

        for card in cards:
            try:
                link_elem = (
                    card.select_one('a[href*="/p/"]')
                    or card.select_one("a._1fQZEK")
                    or card.select_one("a.CGtC5Q")
                    or card.select_one("a.s1Q9rs")
                    or card.select_one("a.wjcEIp")
                )
                raw_href = link_elem.get("href", "") if link_elem else ""
                fsn = cls._extract_flipkart_fsn(card, raw_href)

                if not fsn or fsn in seen_ids:
                    continue

                brand = cls._extract_brand(card, "")
                title = cls._extract_flipkart_title(card, brand)
                if not title or len(title) < 3:
                    continue
                if not brand:
                    brand = cls._extract_brand(card, title)

                if raw_href:
                    clean_path = raw_href.split("?")[0]
                    pid_param = f"?pid={fsn}" if fsn and "pid=" not in clean_path else ""
                    product_url = urljoin(base_url, clean_path + pid_param)
                else:
                    product_url = f"{base_url}/p/itm?pid={fsn}"

                image_url = cls._extract_flipkart_image(card)
                price, original_price = cls._extract_flipkart_prices(card)

                if not price or price <= Decimal("0") or not image_url:
                    continue

                seen_ids.add(fsn)

                # Rating extraction (2026 div.MKiFS6 + legacy _3LWZlK / XQDdHH)
                rating = Decimal("4.50")
                rating_elem = (
                    card.select_one("div.MKiFS6")
                    or card.select_one("div._3LWZlK")
                    or card.select_one("div.XQDdHH")
                    or card.select_one('span[id^="productRating_"]')
                )
                if rating_elem:
                    clean_rating = re.sub(r"[^\d\.]", "", rating_elem.get_text(strip=True))
                    try:
                        parsed_r = Decimal(clean_rating).quantize(Decimal("0.01"))
                        if Decimal("1.0") <= parsed_r <= Decimal("5.0"):
                            rating = parsed_r
                    except (InvalidOperation, ValueError):
                        pass

                # Reviews / Ratings count (2026 span.PvbNMB + legacy _2_R_DZ / Wphh3L)
                reviews_count = 0
                review_elem = (
                    card.select_one("span.PvbNMB")
                    or card.select_one("span._2_R_DZ")
                    or card.select_one("span.Wphh3L")
                )
                if review_elem:
                    rev_text = review_elem.get_text(" ", strip=True)
                    rev_matches = re.findall(r"([\d,]+)\s*(?:Ratings|Reviews)", rev_text, re.IGNORECASE)
                    if rev_matches:
                        clean_num = rev_matches[0].replace(",", "")
                        if clean_num.isdigit():
                            reviews_count = int(clean_num)

                # Details / Specs extraction (2026 ul.HwRTzP li + legacy _1xgFaf)
                details_list = []
                for spec in card.select("ul.HwRTzP li, li.DTBslk, ul._1xgFaf li, div._21A0ih, div.fMghAE"):
                    s_txt = spec.get_text(strip=True)
                    if len(s_txt) > 3 and "₹" not in s_txt:
                        details_list.append(s_txt)
                description = " | ".join(details_list[:5]) if details_list else title

                product_data = {
                    "source_platform": "FLIPKART",
                    "source_id": fsn,
                    "source_url": product_url,
                    "title": title,
                    "name": title[:200],
                    "description": description,
                    "price": price,
                    "original_price": original_price,
                    "brand": brand,
                    "image_url": image_url,
                    "rating": rating,
                    "reviews_count": reviews_count,
                    "source_metadata": {
                        "fsn": fsn,
                        "scraped_from": source_url,
                        "raw_title": title,
                    },
                }
                products.append(product_data)

            except Exception as exc:
                logger.warning(f"Error parsing Flipkart card: {exc}")
                continue

        if not products:
            single = cls.parse_single_product(soup, source_url)
            if single:
                logger.info(f"Successfully extracted single Flipkart product: {single['source_id']}")
                products.append(single)

        logger.info(f"Successfully extracted {len(products)} valid product listings from Flipkart HTML.")
        return products

    @classmethod
    def parse_single_product(cls, soup: BeautifulSoup, source_url: str = "") -> Optional[Dict[str, Any]]:
        """
        Parses a Flipkart single product detail page (/p/itm... or ?pid=...).
        """
        jsonld = _extract_jsonld_product(soup)

        title_elem = (
            soup.select_one("h1._6EBuvd")
            or soup.select_one("h1.VU-ZEz")
            or soup.select_one("span.B_NuCI")
            or soup.select_one("h1")
        )
        title = title_elem.get_text(" ", strip=True) if title_elem else ""
        if (not title or len(title) < 3) and jsonld:
            title = str(jsonld.get("name") or "").strip()
        if not title or len(title) < 3:
            return None

        fsn = cls._extract_flipkart_fsn(soup, source_url)
        if not fsn:
            data_elem = soup.select_one("div[data-id]")
            if data_elem:
                fsn = (data_elem.get("data-id") or "").strip().upper()
        if not fsn:
            return None

        # Price: explicit selling-price classes -> DOM leaf currency -> JSON-LD fallback
        price: Optional[Decimal] = None
        for sel in (
            "div.hZ3P6w",
            "div.v1zwn2e._1psv1zekc",
            "div.Nx9bqj.CxhGGd",
            "div.Nx9bqj",
            "div._30jeq3._16Jk6d",
            "div._30jeq3",
        ):
            el = soup.select_one(sel)
            if el:
                val = AmazonParser._clean_price_string(el.get_text(strip=True))
                if val and val > Decimal("0"):
                    price = val
                    break

        if not price:
            for d in soup.select("div, span"):
                if len(list(d.children)) > 2:
                    continue
                txt = d.get_text(strip=True)
                if txt.startswith("₹") and 2 <= len(txt) <= 16 and not cls._PRICE_IGNORE_RE.search(txt):
                    val = AmazonParser._clean_price_string(txt)
                    if val and val > Decimal("0"):
                        price = val
                        break

        if not price and jsonld and isinstance(jsonld.get("offers"), dict):
            val = AmazonParser._clean_price_string(str(jsonld["offers"].get("price") or ""))
            if val and val > Decimal("0"):
                price = val

        if not price or price <= Decimal("0"):
            return None

        original_price: Optional[Decimal] = None
        strike_elem = soup.select_one("div.kRYCnD, div.yRaY8j.A68aAq, div._3I9_wc._2p6cR8, div.yRaY8j")
        if strike_elem:
            original_price = AmazonParser._clean_price_string(strike_elem.get_text(strip=True))

        # Image: supports new PDP images with no legacy CSS class + og:image / JSON-LD fallback
        image_url = ""
        for sel in (
            "img._396cs4._2amPTt",
            "img._396cs4",
            "img.DByuf4",
            "img._2r_T1I",
            'img[src*="rukminim"]',
        ):
            img_elem = soup.select_one(sel)
            if img_elem:
                cand = _normalize_image_url(img_elem.get("src") or img_elem.get("data-src") or "")
                if _is_valid_product_image(cand):
                    image_url = cand
                    break

        if not image_url and jsonld and jsonld.get("image"):
            raw_img = jsonld["image"][0] if isinstance(jsonld["image"], list) else jsonld["image"]
            image_url = _normalize_image_url(str(raw_img))
        if not image_url:
            og = soup.select_one('meta[property="og:image"]')
            if og:
                image_url = _normalize_image_url(og.get("content", ""))

        brand = cls._extract_brand(soup, title)
        if not brand and jsonld and isinstance(jsonld.get("brand"), dict):
            brand = str(jsonld["brand"].get("name") or "").strip()[:40] or None

        rating = Decimal("4.50")
        rating_elem = soup.select_one("div.MKiFS6, div._3LWZlK, div.XQDdHH")
        if rating_elem:
            clean_rating = re.sub(r"[^\d\.]", "", rating_elem.get_text(strip=True))
            try:
                parsed_r = Decimal(clean_rating).quantize(Decimal("0.01"))
                if Decimal("1.0") <= parsed_r <= Decimal("5.0"):
                    rating = parsed_r
            except Exception:
                pass

        reviews_count = 0
        review_elem = soup.select_one("span.PvbNMB, span._2_R_DZ, span.Wphh3L")
        if review_elem:
            rev_matches = re.findall(r"([\d,]+)\s*(?:Ratings|Reviews)", review_elem.get_text(" ", strip=True), re.IGNORECASE)
            if rev_matches:
                clean_num = rev_matches[0].replace(",", "")
                if clean_num.isdigit():
                    reviews_count = int(clean_num)

        details_list = []
        for spec in soup.select('ul.HwRTzP li, ul._1xgFaf li, div._241VTa, div[class*="U+9u4y"]'):
            s_txt = spec.get_text(strip=True)
            if len(s_txt) > 3 and "₹" not in s_txt:
                details_list.append(s_txt)
        description = " | ".join(details_list[:5]) if details_list else title

        return {
            "source_platform": "FLIPKART",
            "source_id": fsn,
            "source_url": source_url,
            "title": title,
            "name": title[:200],
            "description": description,
            "price": price,
            "original_price": original_price,
            "brand": brand,
            "image_url": image_url,
            "rating": rating,
            "reviews_count": reviews_count,
            "source_metadata": {
                "fsn": fsn,
                "scraped_from": source_url,
                "raw_title": title,
            },
        }

    @staticmethod
    def _extract_brand(card: Any, title: str) -> Optional[str]:
        """Extracts brand from Flipkart card or title."""
        brand_elem = card.select_one("div.Fo1I0b") or card.select_one("div._2WkVRV") or card.select_one("div.s-brand")
        if brand_elem:
            b_text = brand_elem.get_text(strip=True)
            if b_text and len(b_text) < 40:
                return b_text

        return AmazonParser._extract_brand(card, title) if title else None


class MarketplaceParser:
    """
    Unified router that auto-detects marketplace (Amazon or Flipkart)
    from the URL and executes the appropriate HTML parser.
    """

    @classmethod
    def parse_listing(cls, url: str, html: str) -> Tuple[str, List[Dict[str, Any]]]:
        """
        Detects platform from URL and extracts structured product items.
        Returns (platform_name, products_list).
        """
        url_lower = url.lower()
        if "flipkart.com" in url_lower:
            platform = "FLIPKART"
            products = FlipkartParser.parse_listing_html(html, source_url=url)
        else:
            platform = "AMAZON"
            products = AmazonParser.parse_listing_html(html, source_url=url)

        return platform, products
