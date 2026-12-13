"""SQLAlchemy ORM models for users, products, price history, alerts, and force-sub tokens."""

from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    BigInteger,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def utcnow() -> datetime:
    return datetime.now(UTC).replace(tzinfo=None)


class AlertMode(StrEnum):
    ANY_DROP = "any_drop"
    SIGNIFICANT_DROP = "significant_drop"
    TARGET_PRICE = "target_price"
    PERCENT_DROP = "percent_drop"


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    username: Mapped[str | None] = mapped_column(String(128), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    language: Mapped[str] = mapped_column(String(8), default="en", nullable=False)
    digest_frequency: Mapped[str] = mapped_column(String(16), default="off", nullable=False)
    affiliate_enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    significant_drop_pct: Mapped[float] = mapped_column(Float, default=5.0, nullable=False)
    is_banned: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("platform", "external_id", "variant_key", name="uq_platform_ext_variant"),
        Index("ix_products_next_check", "next_check_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    platform: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    external_id: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    variant_key: Mapped[str] = mapped_column(String(128), default="default", nullable=False)

    title: Mapped[str] = mapped_column(String(512), nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    image_url: Mapped[str | None] = mapped_column(Text, nullable=True)
    currency: Mapped[str] = mapped_column(String(8), default="INR", nullable=False)

    current_price: Mapped[float] = mapped_column(Float, nullable=False)
    mrp: Mapped[float | None] = mapped_column(Float, nullable=True)
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    rating: Mapped[float | None] = mapped_column(Float, nullable=True)
    review_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    lowest_ever_price: Mapped[float] = mapped_column(Float, nullable=False)
    lowest_ever_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    highest_ever_price: Mapped[float] = mapped_column(Float, nullable=False)

    available_variants_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    last_checked_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    next_check_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    check_interval_minutes: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    consecutive_failures: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    history: Mapped[list[PriceHistory]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="select",
    )
    tracked_items: Mapped[list[TrackedItem]] = relationship(
        back_populates="product",
        cascade="all, delete-orphan",
        lazy="select",
    )


class PriceHistory(Base):
    __tablename__ = "price_history"
    __table_args__ = (
        Index("ix_price_history_prod_time", "product_id", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    price: Mapped[float] = mapped_column(Float, nullable=False)
    mrp: Mapped[float | None] = mapped_column(Float, nullable=True)
    in_stock: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    recorded_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    product: Mapped[Product] = relationship(back_populates="history")


class TrackedItem(Base):
    __tablename__ = "tracked_items"
    __table_args__ = (
        UniqueConstraint("chat_id", "product_id", name="uq_chat_product"),
        Index("ix_tracked_chat_active", "chat_id", "is_active"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id", ondelete="CASCADE"), nullable=False)

    alert_mode: Mapped[str] = mapped_column(String(32), default=AlertMode.ANY_DROP.value, nullable=False)
    target_price: Mapped[float | None] = mapped_column(Float, nullable=True)
    target_drop_percent: Mapped[float | None] = mapped_column(Float, nullable=True)
    baseline_price: Mapped[float] = mapped_column(Float, nullable=False)
    last_notified_price: Mapped[float | None] = mapped_column(Float, nullable=True)

    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default="normal", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    product: Mapped[Product] = relationship(back_populates="tracked_items")


class PendingRequest(Base):
    """Stores a blocked user's original link/query while waiting for channel join + Try Again."""

    __tablename__ = "pending_requests"

    token: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(BigInteger, nullable=False, index=True)
    chat_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    action_type: Mapped[str] = mapped_column(String(32), nullable=False)
    payload_json: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
