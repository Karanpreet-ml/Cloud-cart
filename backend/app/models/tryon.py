from datetime import datetime, timezone
from typing import Any, Optional, TYPE_CHECKING
from sqlalchemy import String, Text, Boolean, DateTime, ForeignKey, Index
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.product import Product


class VirtualTryOnSession(Base):
    """
    Stores private AI Virtual Try-On generation sessions, consent metadata,
    CV validation metrics, outfit analysis, and strict auto-expiration timestamps.
    """
    __tablename__ = "virtual_tryon_sessions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    tryon_uuid: Mapped[str] = mapped_column(String(36), unique=True, index=True, nullable=False)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    garment_type: Mapped[str] = mapped_column(
        String(30), nullable=False
    )  # upper_body, lower_body, full_body
    consent_given: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    consent_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Private disk storage paths (NEVER served via public /uploads static mount)
    person_image_path: Mapped[str] = mapped_column(String(500), nullable=False)
    generated_image_path: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)

    validation_report: Mapped[Optional[Any]] = mapped_column(JSONB, nullable=True)
    outfit_analysis: Mapped[Optional[Any]] = mapped_column(JSONB, nullable=True)

    status: Mapped[str] = mapped_column(
        String(30), default="PENDING", index=True, nullable=False
    )  # PENDING, COMPLETED, FAILED
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    error_message: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    user: Mapped["User"] = relationship("User")
    product: Mapped["Product"] = relationship("Product")

    __table_args__ = (
        Index("ix_tryon_user_created", "user_id", "created_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<VirtualTryOnSession uuid={self.tryon_uuid} user_id={self.user_id} "
            f"product_id={self.product_id} status='{self.status}' is_mock={self.is_mock}>"
        )
