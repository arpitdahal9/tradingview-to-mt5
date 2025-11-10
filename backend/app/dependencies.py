import hmac
import logging
from hashlib import sha256
from typing import Annotated, Generator

from fastapi import Depends, Header, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBasic, HTTPBasicCredentials
from fastapi.security.http import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .config import Settings, get_settings
from .database import SessionLocal

logger = logging.getLogger(__name__)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_app_settings() -> Settings:
    return get_settings()


def verify_webhook_signature(
    settings: Annotated[Settings, Depends(get_app_settings)],
    signature_header: Annotated[str | None, Header(None)],
    raw_body: bytes = b"",
) -> bool:
    header_name = settings.security.webhook_signature_header
    signature = signature_header
    if signature is None:
        logger.warning("Missing webhook signature header %s", header_name)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing webhook signature.",
        )

    secret = settings.security.tradingview_hmac_secret.encode()
    computed = hmac.new(secret, raw_body, sha256).hexdigest()
    if not hmac.compare_digest(computed, signature):
        logger.error("Invalid webhook signature.")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature.",
        )
    return True


bearer_scheme = HTTPBearer(auto_error=False)


def authenticate_ea(
    settings: Annotated[Settings, Depends(get_app_settings)],
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
) -> None:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization header.",
        )
    token = credentials.credentials
    if not hmac.compare_digest(token, settings.security.ea_api_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API token.",
        )


basic_auth = HTTPBasic(auto_error=False)


def authenticate_dashboard(
    settings: Annotated[Settings, Depends(get_app_settings)],
    credentials: Annotated[HTTPBasicCredentials | None, Depends(basic_auth)],
) -> HTTPBasicCredentials:
    if credentials is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required",
            headers={"WWW-Authenticate": "Basic"},
        )
    if not (
        hmac.compare_digest(credentials.username, settings.security.dashboard_username)
        and hmac.compare_digest(credentials.password, settings.security.dashboard_password)
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Basic"},
        )
    return credentials

