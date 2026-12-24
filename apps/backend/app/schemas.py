from decimal import Decimal
from pydantic import BaseModel, Field


class QuoteInput(BaseModel):
    direction_id: int
    amount: Decimal = Field(gt=0)


class RequestCreate(QuoteInput):
    user_note: str | None = Field(default=None, max_length=1000)
    idempotency_key: str = Field(min_length=8, max_length=80)


class StatusUpdate(BaseModel):
    status: str
    comment: str | None = Field(default=None, max_length=1000)


class DirectionInput(BaseModel):
    from_code: str = Field(min_length=3, max_length=8)
    to_code: str = Field(min_length=3, max_length=8)
    rate: Decimal = Field(gt=0)
    commission_percent: Decimal = Field(default=Decimal("0"), ge=0, le=100)
    min_amount: Decimal = Field(default=Decimal("1"), gt=0)
    max_amount: Decimal = Field(default=Decimal("1000000"), gt=0)
    is_active: bool = True
