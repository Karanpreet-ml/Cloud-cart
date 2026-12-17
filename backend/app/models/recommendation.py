from datetime import datetime, timezone
from typing import Optional, TYPE_CHECKING
from sqlalchemy import String, Integer, Float, DateTime, ForeignKey, Index, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship
from app.db.base import Base

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.product import Product
    from app.models.category import Category


class InteractionType:
    VIEW = "VIEW"
    CLICK = "CLICK"
    CART_ADD = "CART_ADD"
    PURCHASE = "PURCHASE"

    WEIGHTS = {
        VIEW: 1.0,
        CLICK: 1.5,
        CART_ADD: 3.0,
        PURCHASE: 5.0,
    }


class UserInteraction(Base):
    """
    Tracks real customer product interactions (views, clicks, cart additions, purchases).
    Supports both authenticated users (user_id) and anonymous visitors (session_id).
    """
    __tablename__ = "user_interactions"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    session_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, index=True
    )
    product_id: Mapped[int] = mapped_column(
        ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True
    )
    category_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("categories.id", ondelete="SET NULL"), nullable=True, index=True
    )
    interaction_type: Mapped[str] = mapped_column(
        String(30), nullable=False, index=True
    )  # VIEW, CLICK, CART_ADD, PURCHASE
    weight: Mapped[float] = mapped_column(Float, default=1.0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
        index=True,
    )

    # Relationships
    user: Mapped[Optional["User"]] = relationship("User")
    product: Mapped["Product"] = relationship("Product")
    category: Mapped[Optional["Category"]] = relationship("Category")

    __table_args__ = (
        Index("ix_user_interactions_user_created", "user_id", "created_at"),
        Index("ix_user_interactions_session_created", "session_id", "created_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<UserInteraction id={self.id} user_id={self.user_id} "
            f"session_id={self.session_id} product_id={self.product_id} type='{self.interaction_type}'>"
        )


class UserCategoryPreference(Base):
    """
    Stores computed category affinity scores derived from browsing, cart, and purchase activity.
    """
    __tablename__ = "user_category_preferences"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True
    )
    session_id: Mapped[Optional[str]] = mapped_column(
        String(100), nullable=True, index=True
    )
    category_id: Mapped[int] = mapped_column(
        ForeignKey("categories.id", ondelete="CASCADE"), nullable=False, index=True
    )
    preference_score: Mapped[float] = mapped_column(Float, default=0.0, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    user: Mapped[Optional["User"]] = relationship("User")
    category: Mapped["Category"] = relationship("Category")

    __table_args__ = (
        UniqueConstraint("user_id", "category_id", name="uq_user_category_pref"),
        UniqueConstraint("session_id", "category_id", name="uq_session_category_pref"),
    )

    def __repr__(self) -> str:
        return (
            f"<UserCategoryPreference id={self.id} user_id={self.user_id} "
            f"category_id={self.category_id} score={self.preference_score}>"
        )
