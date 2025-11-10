import hmac
import json
import logging
from datetime import datetime, timedelta
from hashlib import sha256
from typing import Any, Dict

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..dependencies import get_db
from ..models import OrderEvent, OrderStatus, TradeOrder

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/webhook", tags=["webhook"])


def _extract_value(data: Dict[str, Any], *keys: str) -> Any | None:
    for key in keys:
        if key in data and data[key] not in (None, ""):
            return data[key]
    return None


def _normalize_payload(payload: Dict[str, Any]) -> Dict[str, Any]:
    normalized: Dict[str, Any] = {}
    normalized["symbol"] = _extract_value(
        payload,
        "symbol",
        "ticker",
        "tickerid",
        "ticker_id",
        "pair",
        "market",
    )
    normalized["order_type"] = _extract_value(
        payload,
        "order_type",
        "side",
        "action",
        "signal",
        "direction",
        "type",
    )
    normalized["lot_size"] = _extract_value(
        payload,
        "lot_size",
        "qty",
        "quantity",
        "size",
        "volume",
    )
    normalized["stop_loss"] = _extract_value(payload, "stop_loss", "sl", "stop")
    normalized["take_profit"] = _extract_value(
        payload,
        "take_profit",
        "tp",
        "target",
        "profit_target",
    )
    normalized["comment"] = _extract_value(payload, "comment", "note", "label")
    normalized["alert_id"] = _extract_value(
        payload, "alert_id", "id", "alertId", "alert-id"
    )
    missing = [key for key in ("symbol", "order_type", "lot_size") if not normalized.get(key)]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing required fields: {', '.join(missing)}",
        )
    return normalized


@router.post("/tradingview", status_code=status.HTTP_201_CREATED)
async def receive_tradingview_webhook(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    raw_body = await request.body()
    signature_header_name = settings.security.webhook_signature_header
    signature = request.headers.get(signature_header_name)
    if signature is None:
        logger.warning("Webhook received without signature header %s", signature_header_name)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing webhook signature.",
        )

    secret = settings.security.tradingview_hmac_secret.encode()
    computed = hmac.new(secret, raw_body, sha256).hexdigest()

    if not hmac.compare_digest(signature, computed):
        logger.error("Invalid webhook signature: %s", signature)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature.",
        )

    try:
        payload = json.loads(raw_body.decode())
    except json.JSONDecodeError as exc:
        logger.exception("Invalid JSON payload.")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid JSON payload: {exc}",
        ) from exc

    if not isinstance(payload, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Payload must be a JSON object.",
        )

    normalized = _normalize_payload(payload)

    order = TradeOrder(
        tradingview_alert_id=normalized.get("alert_id"),
        symbol=normalized["symbol"].upper(),
        order_type=normalized["order_type"].upper(),
        lot_size=float(normalized["lot_size"]),
        stop_loss=float(normalized["stop_loss"]) if normalized.get("stop_loss") else None,
        take_profit=float(normalized["take_profit"]) if normalized.get("take_profit") else None,
        comment=normalized.get("comment"),
        status=OrderStatus.PENDING,
        attempt_count=0,
        max_attempts=settings.retry.max_attempts,
        available_at=datetime.utcnow(),
        raw_payload=payload,
    )

    db.add(order)
    db.flush()

    event = OrderEvent(
        order_id=order.id,
        event_type="received",
        message="Alert received and queued.",
        payload={"headers": dict(request.headers)},
    )
    db.add(event)
    db.commit()

    logger.info("Queued order %s for %s %s", order.id, order.order_type, order.symbol)
    return {"order_id": order.id, "status": order.status.value}

