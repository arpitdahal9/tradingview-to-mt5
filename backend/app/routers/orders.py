from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..dependencies import authenticate_ea, get_db
from ..models import OrderEvent, OrderStatus, TradeOrder
from ..schemas import OrderClaimResponse, OrderReportRequest
from ..services.notifications import send_telegram_message

router = APIRouter(prefix="/orders", tags=["orders"])


@router.post(
    "/claim",
    response_model=OrderClaimResponse,
    status_code=status.HTTP_200_OK,
    dependencies=[Depends(authenticate_ea)],
)
def claim_order(
    db: Session = Depends(get_db),
) -> OrderClaimResponse | None:
    now = datetime.utcnow()
    stmt = (
        select(TradeOrder)
        .where(
            TradeOrder.status == OrderStatus.PENDING,
            TradeOrder.available_at <= now,
        )
        .order_by(TradeOrder.received_at.asc())
        .limit(1)
    )
    order: TradeOrder | None = db.scalar(stmt)
    if order is None:
        raise HTTPException(status_code=status.HTTP_204_NO_CONTENT)

    order.status = OrderStatus.CLAIMED
    order.picked_at = now
    order.attempt_count += 1
    order.available_at = now

    event = OrderEvent(
        order_id=order.id,
        event_type="claimed",
        message="Order claimed by EA.",
        payload={"attempt": order.attempt_count},
    )
    db.add(event)
    db.commit()
    db.refresh(order)

    return OrderClaimResponse(
        id=order.id,
        symbol=order.symbol,
        order_type=order.order_type,
        lot_size=order.lot_size,
        stop_loss=order.stop_loss,
        take_profit=order.take_profit,
        comment=order.comment,
        attempt_count=order.attempt_count,
        max_attempts=order.max_attempts,
        received_at=order.received_at,
    )


@router.post(
    "/{order_id}/report",
    dependencies=[Depends(authenticate_ea)],
)
async def report_execution(
    order_id: str,
    report: OrderReportRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> dict[str, str]:
    order = db.get(TradeOrder, order_id)
    if order is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found.")

    if order.status not in {OrderStatus.CLAIMED, OrderStatus.PENDING}:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Order not in a claimable state."
        )

    now = datetime.utcnow()
    latency_ms = report.latency_ms
    if latency_ms is None and order.received_at:
        latency_ms = int((now - order.received_at).total_seconds() * 1000)

    if report.success:
        order.status = OrderStatus.EXECUTED
        order.executed_at = now
        order.latency_ms = latency_ms
        order.last_error = None
        message = f"Order executed successfully. Ticket={report.mt_ticket}"
        event_payload = report.model_dump()
        event = OrderEvent(
            order_id=order.id,
            event_type="executed",
            message=message,
            payload=event_payload,
        )
        db.add(event)
        db.commit()
        db.refresh(order)

        await send_telegram_message(
            settings,
            f"✅ Trade executed\nSymbol: {order.symbol}\nSide: {order.order_type}\nLots: {order.lot_size}\nTicket: {report.mt_ticket or 'n/a'}",
        )
        return {"status": "executed"}

    order.last_error = report.error_message or "Execution failed"
    order.latency_ms = latency_ms

    backoff_seconds = settings.retry.backoff_base_seconds * (2 ** max(order.attempt_count - 1, 0))

    if order.attempt_count < order.max_attempts:
        order.status = OrderStatus.PENDING
        order.available_at = now + timedelta(seconds=backoff_seconds)
        event_type = "retry_scheduled"
        event_message = (
            f"Execution failed. Will retry in {backoff_seconds:.1f}s "
            f"(attempt {order.attempt_count + 1}/{order.max_attempts})."
        )
    else:
        order.status = OrderStatus.FAILED
        order.available_at = now
        event_type = "failed"
        event_message = "Execution failed. Max attempts reached."

    event = OrderEvent(
        order_id=order.id,
        event_type=event_type,
        message=event_message,
        payload=report.model_dump(),
    )
    db.add(event)
    db.commit()
    db.refresh(order)

    await send_telegram_message(
        settings,
        f"⚠️ Trade failed\nSymbol: {order.symbol}\nSide: {order.order_type}\nLots: {order.lot_size}\nError: {order.last_error}",
    )

    return {"status": order.status.value}

