"""
Official TryOnCloud API Integration Client.
POST https://www.tryoncloud.com/api/v1/generate
Authenticates via X-API-KEY header (strictly server-side), sends multipart
`garment_image` and `person_image` fields, and reads PNG image bytes.
"""
import io
import os
import re
import logging
from typing import Optional, Tuple
from urllib.parse import urlparse

import httpx
from PIL import Image, ImageDraw

from app.core.config import settings

logger = logging.getLogger("cloudcart.tryon.client")


class TryOnCloudError(Exception):
    """Structured exception for TryOnCloud API, credit, timeout, or upstream errors."""

    def __init__(self, message: str, status_code: int = 502, error_code: str = "TRYON_API_ERROR"):
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_code = error_code


class TryOnCloudClient:
    """Client for official TryOnCloud API + explicit integration test mock mode."""

    REQUEST_TIMEOUT_SECONDS = 90.0

    @staticmethod
    def load_garment_image_bytes(image_url: Optional[str]) -> bytes:
        """
        Safely loads the product garment image either from local disk (/uploads/...)
        or via HTTPS fetch, normalizing to clean RGB PNG bytes.
        """
        if not image_url:
            raise TryOnCloudError(
                "Product garment image URL is missing.",
                status_code=400,
                error_code="MISSING_GARMENT_IMAGE",
            )

        raw_bytes: Optional[bytes] = None
        clean_url = image_url.strip()

        if clean_url.startswith("/uploads/"):
            rel_path = clean_url.lstrip("/").replace("uploads/", "", 1)
            local_path = os.path.normpath(os.path.join(settings.UPLOAD_DIR, rel_path))
            if not local_path.startswith(os.path.abspath(settings.UPLOAD_DIR)):
                raise TryOnCloudError("Invalid garment image path.", status_code=400, error_code="INVALID_PATH")
            if not os.path.exists(local_path):
                raise TryOnCloudError("Local garment image file not found.", status_code=404, error_code="NOT_FOUND")
            with open(local_path, "rb") as f:
                raw_bytes = f.read()
        else:
            parsed = urlparse(clean_url)
            if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
                raise TryOnCloudError(
                    "Garment image URL must be a valid HTTP/HTTPS URL.",
                    status_code=400,
                    error_code="INVALID_GARMENT_URL",
                )
            try:
                # Prefer full-resolution Amazon CDN asset when thumbnail resize suffix is present
                candidate_urls = [clean_url]
                hi_res_url = re.sub(r"\._[^.]+(?=\.(?:jpg|jpeg|png|webp)(?:\?.*)?$)", "", clean_url)
                if hi_res_url and hi_res_url != clean_url:
                    candidate_urls.insert(0, hi_res_url)

                with httpx.Client(timeout=20.0, follow_redirects=True) as client:
                    last_exc: Optional[Exception] = None
                    for fetch_url in candidate_urls:
                        try:
                            resp = client.get(fetch_url)
                            resp.raise_for_status()
                            raw_bytes = resp.content
                            break
                        except Exception as inner_exc:
                            last_exc = inner_exc
                    if raw_bytes is None:
                        raise last_exc or RuntimeError("Empty response")
            except httpx.TimeoutException:
                raise TryOnCloudError(
                    "Timed out downloading garment image.",
                    status_code=504,
                    error_code="GARMENT_FETCH_TIMEOUT",
                )
            except Exception as exc:
                raise TryOnCloudError(
                    f"Unable to fetch garment image: {exc}",
                    status_code=502,
                    error_code="GARMENT_FETCH_FAILED",
                )

        try:
            with Image.open(io.BytesIO(raw_bytes)) as img:
                rgb = img.convert("RGB")
                rgb.thumbnail((1024, 1365), Image.Resampling.LANCZOS)
                buf = io.BytesIO()
                rgb.save(buf, format="PNG", optimize=True)
                return buf.getvalue()
        except Exception as exc:
            raise TryOnCloudError(
                f"Invalid garment image format: {exc}",
                status_code=400,
                error_code="INVALID_GARMENT_FORMAT",
            )

    @classmethod
    def generate_tryon(
        cls,
        person_image_bytes: bytes,
        garment_image_url: Optional[str],
        force_mock: Optional[bool] = None,
    ) -> Tuple[bytes, bool]:
        """
        Generates Virtual Try-On PNG image bytes.
        Returns (png_bytes, is_mock).
        Never mistakes mock output for real TryOnCloud AI output.
        """
        garment_bytes = cls.load_garment_image_bytes(garment_image_url)
        use_mock = settings.TRYONCLOUD_MOCK_MODE if force_mock is None else force_mock

        if use_mock:
            logger.info("Executing TryOnCloud MOCK integration mode (is_mock=True).")
            return cls._generate_mock_composite_png(person_image_bytes, garment_bytes), True

        api_key = (settings.TRYONCLOUD_API_KEY or "").strip()
        if not api_key:
            raise TryOnCloudError(
                "TryOnCloud API key is not configured in backend .env (TRYONCLOUD_API_KEY).",
                status_code=503,
                error_code="API_KEY_NOT_CONFIGURED",
            )

        endpoint = settings.TRYONCLOUD_API_URL
        headers = {
            "X-API-KEY": api_key,
            "Accept": "image/png, application/json",
        }
        files = {
            "person_image": ("person.png", person_image_bytes, "image/png"),
            "garment_image": ("garment.png", garment_bytes, "image/png"),
        }

        try:
            with httpx.Client(timeout=cls.REQUEST_TIMEOUT_SECONDS) as client:
                response = client.post(endpoint, headers=headers, files=files)
        except httpx.TimeoutException:
            raise TryOnCloudError(
                "TryOnCloud AI generation timed out. Please try again in a moment.",
                status_code=504,
                error_code="UPSTREAM_TIMEOUT",
            )
        except httpx.RequestError as exc:
            logger.error(f"TryOnCloud network failure: {exc}")
            raise TryOnCloudError(
                "Unable to reach TryOnCloud generation service. Please try again later.",
                status_code=502,
                error_code="UPSTREAM_UNREACHABLE",
            )

        if response.status_code == 200:
            content_type = (response.headers.get("content-type") or "").lower()
            raw_out = response.content
            # Verify valid PNG/image bytes
            try:
                with Image.open(io.BytesIO(raw_out)) as out_img:
                    buf = io.BytesIO()
                    out_img.convert("RGB").save(buf, format="PNG")
                    return buf.getvalue(), False
            except Exception as exc:
                logger.error(f"TryOnCloud returned 200 with invalid image ({content_type}): {exc}")
                raise TryOnCloudError(
                    "TryOnCloud returned an unreadable image payload.",
                    status_code=502,
                    error_code="INVALID_UPSTREAM_IMAGE",
                )

        # Structured upstream error mapping
        upstream_detail = ""
        try:
            err_json = response.json()
            upstream_detail = err_json.get("detail") or err_json.get("message") or err_json.get("error") or ""
        except Exception:
            upstream_detail = response.text[:250]

        if response.status_code in (401, 403):
            raise TryOnCloudError(
                "TryOnCloud API authentication failed. Please verify backend TRYONCLOUD_API_KEY.",
                status_code=502,
                error_code="UPSTREAM_AUTH_FAILED",
            )
        if response.status_code == 402:
            raise TryOnCloudError(
                "TryOnCloud API free allowance / credits exhausted.",
                status_code=402,
                error_code="INSUFFICIENT_CREDITS",
            )
        if response.status_code == 429:
            raise TryOnCloudError(
                "TryOnCloud API rate limit exceeded. Please wait before generating again.",
                status_code=429,
                error_code="UPSTREAM_RATE_LIMIT",
            )
        if response.status_code in (400, 422):
            raise TryOnCloudError(
                f"TryOnCloud rejected the input images: {upstream_detail or 'Invalid photo or garment pose.'}",
                status_code=400,
                error_code="UPSTREAM_INVALID_INPUT",
            )

        raise TryOnCloudError(
            f"TryOnCloud generation failed (HTTP {response.status_code}): {upstream_detail or 'Upstream service error.'}",
            status_code=502,
            error_code="UPSTREAM_ERROR",
        )

    @staticmethod
    def _generate_mock_composite_png(person_bytes: bytes, garment_bytes: bytes) -> bytes:
        """
        Generates a clearly labeled PNG preview ONLY when TRYONCLOUD_MOCK_MODE=true
        for integration testing without burning API credits.
        """
        with Image.open(io.BytesIO(person_bytes)) as p_img, Image.open(io.BytesIO(garment_bytes)) as g_img:
            p_rgb = p_img.convert("RGB")
            canvas = p_rgb.copy()
            # Overlay garment thumbnail cleanly in corner + explicit MOCK badge
            thumb_size = (max(120, canvas.width // 4), max(120, canvas.width // 4))
            g_thumb = g_img.convert("RGB")
            g_thumb.thumbnail(thumb_size, Image.Resampling.LANCZOS)

            pad = 16
            bx = canvas.width - g_thumb.width - pad
            by = canvas.height - g_thumb.height - pad
            draw = ImageDraw.Draw(canvas)
            draw.rectangle([bx - 4, by - 4, bx + g_thumb.width + 4, by + g_thumb.height + 4], fill=(255, 255, 255), outline=(239, 35, 60), width=3)
            canvas.paste(g_thumb, (bx, by))

            # Explicit transparent-safe top watermark banner so mock is NEVER mistaken for live AI
            draw.rectangle([0, 0, canvas.width, 34], fill=(15, 23, 42))
            draw.text((12, 10), "TRYONCLOUD MOCK INTEGRATION MODE (NOT REAL AI OUTPUT)", fill=(255, 255, 255))

            buf = io.BytesIO()
            canvas.save(buf, format="PNG")
            return buf.getvalue()


tryoncloud_client = TryOnCloudClient()
