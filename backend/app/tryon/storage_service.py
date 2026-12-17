"""
Private Try-On Image Storage, Automatic Expiration Cleanup, and Per-User Rate Limiting.
Images are stored OUTSIDE the public /uploads mount and served strictly through
owner-authenticated API routes.
"""
import os
import shutil
import logging
from datetime import datetime, timedelta, timezone
from typing import Tuple

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.tryon import VirtualTryOnSession

logger = logging.getLogger("cloudcart.tryon.storage")

BACKEND_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
PRIVATE_TRYON_DIR = os.path.join(BACKEND_ROOT, "private_uploads", "tryon")
os.makedirs(PRIVATE_TRYON_DIR, exist_ok=True)


class TryOnStorageService:
    """Manages private user photos, expiry cleanup, and hourly rate limiting."""

    @staticmethod
    def _ensure_safe_subpath(relative_path: str) -> str:
        full_path = os.path.abspath(os.path.join(PRIVATE_TRYON_DIR, relative_path))
        base_abs = os.path.abspath(PRIVATE_TRYON_DIR)
        if not full_path.startswith(base_abs + os.sep) and full_path != base_abs:
            raise ValueError("Path traversal detected in private storage access.")
        return full_path

    @classmethod
    def save_session_images(
        cls,
        user_id: int,
        tryon_uuid: str,
        person_bytes: bytes,
        generated_bytes: bytes,
    ) -> Tuple[str, str]:
        """Stores person and generated PNGs privately and returns relative paths."""
        rel_dir = os.path.join(f"user_{user_id}", tryon_uuid)
        abs_dir = cls._ensure_safe_subpath(rel_dir)
        os.makedirs(abs_dir, exist_ok=True)

        person_rel = os.path.join(rel_dir, "person.png")
        gen_rel = os.path.join(rel_dir, "generated.png")

        with open(cls._ensure_safe_subpath(person_rel), "wb") as f:
            f.write(person_bytes)
        with open(cls._ensure_safe_subpath(gen_rel), "wb") as f:
            f.write(generated_bytes)

        return person_rel, gen_rel

    @classmethod
    def read_private_image(cls, relative_path: str) -> bytes:
        abs_path = cls._ensure_safe_subpath(relative_path)
        if not os.path.exists(abs_path):
            raise FileNotFoundError("Try-On image has expired or been deleted.")
        with open(abs_path, "rb") as f:
            return f.read()

    @classmethod
    def delete_session_files(cls, session: VirtualTryOnSession) -> None:
        """Immediately deletes stored images for a try-on session."""
        try:
            rel_dir = os.path.join(f"user_{session.user_id}", session.tryon_uuid)
            abs_dir = cls._ensure_safe_subpath(rel_dir)
            if os.path.exists(abs_dir):
                shutil.rmtree(abs_dir, ignore_errors=True)
        except Exception as exc:
            logger.warning(f"Failed deleting try-on directory for {session.tryon_uuid}: {exc}")

    @classmethod
    def cleanup_expired_sessions(cls, db: Session) -> int:
        """Deletes expired try-on files from disk and removes expired DB records."""
        now = datetime.now(timezone.utc)
        expired = (
            db.query(VirtualTryOnSession)
            .filter(VirtualTryOnSession.expires_at < now)
            .all()
        )
        if not expired:
            return 0

        count = 0
        for s in expired:
            cls.delete_session_files(s)
            db.delete(s)
            count += 1
        try:
            db.commit()
            logger.info(f"Cleaned up {count} expired Virtual Try-On sessions.")
        except Exception as exc:
            db.rollback()
            logger.warning(f"Error committing try-on cleanup: {exc}")
            return 0
        return count

    @classmethod
    def check_rate_limit(cls, db: Session, user_id: int) -> Tuple[bool, int, int]:
        """
        Checks user generation count in the past hour.
        Returns (allowed, used_count, limit).
        """
        limit = settings.TRYON_RATE_LIMIT_PER_HOUR
        one_hour_ago = datetime.now(timezone.utc) - timedelta(hours=1)
        used = (
            db.query(VirtualTryOnSession)
            .filter(
                VirtualTryOnSession.user_id == user_id,
                VirtualTryOnSession.created_at >= one_hour_ago,
                VirtualTryOnSession.status == "COMPLETED",
            )
            .count()
        )
        return used < limit, used, limit


tryon_storage = TryOnStorageService()
