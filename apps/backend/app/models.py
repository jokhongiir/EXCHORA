from datetime import datetime, timezone
from decimal import Decimal
from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.db import Base


def now():
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[str] = mapped_column(String(40), unique=True, index=True)
    username: Mapped[str | None] = mapped_column(String(100), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    language: Mapped[str] = mapped_column(String(8), default="ru")
    is_blocked: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class Direction(Base):
    __tablename__ = "exchange_directions"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    from_code: Mapped[str] = mapped_column(String(8), index=True)
    to_code: Mapped[str] = mapped_column(String(8), index=True)
    rate: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    commission_percent: Mapped[Decimal] = mapped_column(Numeric(8, 4), default=Decimal("0"))
    min_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=Decimal("1"))
    max_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2), default=Decimal("1000000"))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class RateHistory(Base):
    __tablename__ = "rate_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    direction_id: Mapped[int] = mapped_column(ForeignKey("exchange_directions.id"), index=True)
    old_rate: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    new_rate: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    changed_by: Mapped[str] = mapped_column(String(80), default="admin-token")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ExchangeRequest(Base):
    __tablename__ = "exchange_requests"
    __table_args__ = (UniqueConstraint("user_id", "idempotency_key"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_number: Mapped[str] = mapped_column(String(24), unique=True, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    direction_id: Mapped[int] = mapped_column(ForeignKey("exchange_directions.id"))
    from_code: Mapped[str] = mapped_column(String(8))
    to_code: Mapped[str] = mapped_column(String(8))
    from_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    to_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    applied_rate: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    commission_amount: Mapped[Decimal] = mapped_column(Numeric(20, 2))
    status: Mapped[str] = mapped_column(String(24), default="PENDING", index=True)
    user_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    admin_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    idempotency_key: Mapped[str] = mapped_column(String(80))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, index=True)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class RequestStatusHistory(Base):
    __tablename__ = "request_status_history"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    request_id: Mapped[int] = mapped_column(ForeignKey("exchange_requests.id"), index=True)
    old_status: Mapped[str | None] = mapped_column(String(24), nullable=True)
    new_status: Mapped[str] = mapped_column(String(24))
    changed_by_type: Mapped[str] = mapped_column(String(20))
    changed_by_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    comment: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class AuditLog(Base):
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    action: Mapped[str] = mapped_column(String(80))
    entity_type: Mapped[str] = mapped_column(String(40))
    entity_id: Mapped[str] = mapped_column(String(80))
    details: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
