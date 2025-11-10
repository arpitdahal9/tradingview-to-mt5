from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel, Field, field_validator

from .models import OrderStatus


class TradingViewAlert(BaseModel):
    symbol: str = Field(..., examples=["EURUSD"])
    order_type: str = Field(..., alias="side", examples=["BUY", "SELL"])
    lot_size: float = Field(..., alias="qty", gt=0)
    stop_loss: Optional[float] = Field(None, alias="sl")
    take_profit: Optional[float] = Field(None, alias="tp")
    comment: Optional[str] = Field(None, alias="comment")
    alert_id: Optional[str] = Field(None, alias="alert_id")

    @field_validator("order_type", mode="before")
    @classmethod
    def normalize_order_type(cls, value: str) -> str:
        if not isinstance(value, str):
            raise ValueError("Order type must be a string.")
        value_upper = value.upper()
        if value_upper not in {"BUY", "SELL"}:
            raise ValueError("Order type must be BUY or SELL.")
        return value_upper

    @field_validator("symbol")
    @classmethod
    def strip_symbol(cls, value: str) -> str:
        return value.strip().upper()


class WebhookRequest(BaseModel):
    alert: TradingViewAlert
    raw: Dict[str, Any]
    received_at: datetime


class OrderClaimResponse(BaseModel):
    id: str
    symbol: str
    order_type: str
    lot_size: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    comment: Optional[str]
    attempt_count: int
    max_attempts: int
    received_at: datetime


class OrderReportRequest(BaseModel):
    success: bool
    mt_ticket: Optional[int] = Field(None, ge=0)
    error_message: Optional[str] = None
    executed_price: Optional[float] = Field(None, ge=0)
    filled_lots: Optional[float] = Field(None, ge=0)
    latency_ms: Optional[int] = Field(None, ge=0)


class OrderListItem(BaseModel):
    id: str
    symbol: str
    order_type: str
    lot_size: float
    stop_loss: Optional[float]
    take_profit: Optional[float]
    status: OrderStatus
    attempt_count: int
    last_error: Optional[str]
    received_at: datetime
    picked_at: Optional[datetime]
    executed_at: Optional[datetime]
    latency_ms: Optional[int]

    class Config:
        from_attributes = True

