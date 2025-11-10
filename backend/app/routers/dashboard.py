from fastapi import APIRouter, Depends, Request
from fastapi.responses import HTMLResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..dependencies import authenticate_dashboard, get_db
from ..models import TradeOrder

templates = Jinja2Templates(directory="backend/app/templates")

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


@router.get("/", response_class=HTMLResponse)
def dashboard(
    request: Request,
    db: Session = Depends(get_db),
    _: object = Depends(authenticate_dashboard),
) -> HTMLResponse:
    orders = db.scalars(
        select(TradeOrder).order_by(TradeOrder.received_at.desc()).limit(50)
    ).all()
    return templates.TemplateResponse(
        "dashboard.html",
        {
            "request": request,
            "orders": orders,
        },
    )

