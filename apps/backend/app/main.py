import hashlib
import hmac
import json
import secrets
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP
from urllib.parse import parse_qsl

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db import Base, engine, get_db
from app.models import AuditLog, Direction, ExchangeRequest, RateHistory, RequestStatusHistory, User
from app.schemas import DirectionInput, QuoteInput, RequestCreate, StatusUpdate

Base.metadata.create_all(bind=engine)
app = FastAPI(title="EXCHORA API", version="0.1.0", description="Currency exchange request management API")
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in settings.cors_origins.split(",")], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])

STATUSES = {"PENDING", "REVIEWING", "WAITING_PAYMENT", "PAYMENT_REVIEW", "PROCESSING", "COMPLETED", "REJECTED", "CANCELLED", "EXPIRED"}
SUPPORTED_CURRENCIES = {"USD", "RUB", "UZS", "KZT"}
TRANSITIONS = {"PENDING": {"REVIEWING", "CANCELLED", "EXPIRED"}, "REVIEWING": {"WAITING_PAYMENT", "PROCESSING", "REJECTED", "CANCELLED"}, "WAITING_PAYMENT": {"PAYMENT_REVIEW", "CANCELLED", "EXPIRED"}, "PAYMENT_REVIEW": {"PROCESSING", "REJECTED"}, "PROCESSING": {"COMPLETED", "REJECTED"}, "COMPLETED": set(), "REJECTED": set(), "CANCELLED": set(), "EXPIRED": set()}


def user_auth(authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> User:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Authentication required")
    raw = authorization[7:]
    try:
        user_id, sig = raw.split(".", 1)
        expected = hmac.new((settings.telegram_bot_token or "local-dev-session-key").encode(), user_id.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(sig, expected):
            raise ValueError()
        user = db.get(User, int(user_id))
        if not user or user.is_blocked:
            raise ValueError()
        return user
    except (ValueError, TypeError):
        raise HTTPException(401, "Invalid or blocked session")


def admin_auth(authorization: str | None = Header(default=None)):
    if not authorization or not hmac.compare_digest(authorization.removeprefix("Bearer "), settings.admin_token):
        raise HTTPException(403, "Administrator access required")


def direction_dict(d: Direction):
    return {"id": d.id, "from_code": d.from_code, "to_code": d.to_code, "rate": str(d.rate), "commission_percent": str(d.commission_percent), "min_amount": str(d.min_amount), "max_amount": str(d.max_amount), "is_active": d.is_active, "updated_at": d.updated_at.isoformat()}


def quote(d: Direction, amount: Decimal):
    if not d.is_active:
        raise HTTPException(400, "This exchange direction is unavailable")
    if amount < d.min_amount or amount > d.max_amount:
        raise HTTPException(400, f"Amount must be between {d.min_amount} and {d.max_amount} {d.from_code}")
    gross = amount * d.rate
    fee = (gross * d.commission_percent / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return {"amount": str(amount), "rate": str(d.rate), "commission_amount": str(fee), "receive_amount": str((gross - fee).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)), "from_code": d.from_code, "to_code": d.to_code}


@app.get("/health")
def health():
    return {"status": "ok", "service": "exchora-api"}


@app.post("/api/v1/auth/telegram")
def telegram_auth(payload: dict, db: Session = Depends(get_db)):
    init_data = payload.get("init_data", "")
    if settings.telegram_bot_token:
        try:
            values = dict(parse_qsl(init_data, keep_blank_values=True))
            supplied_hash = values.pop("hash")
            check = "\n".join(f"{k}={v}" for k, v in sorted(values.items()))
            secret = hmac.new(b"WebAppData", settings.telegram_bot_token.encode(), hashlib.sha256).digest()
            digest = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
            if not hmac.compare_digest(digest, supplied_hash) or int(time.time()) - int(values.get("auth_date", "0")) > 86400:
                raise ValueError()
            tg = json.loads(values["user"])
        except Exception:
            raise HTTPException(401, "Invalid Telegram WebApp data")
    else:
        # Local preview only. Configure the bot token to require Telegram signature verification.
        tg = payload.get("dev_user")
        if not isinstance(tg, dict) or not tg.get("id"):
            raise HTTPException(503, "Set TELEGRAM_BOT_TOKEN to enable Telegram login")
    user = db.scalar(select(User).where(User.telegram_id == str(tg["id"])))
    if not user:
        user = User(telegram_id=str(tg["id"]), username=tg.get("username"), first_name=tg.get("first_name"), last_name=tg.get("last_name"))
        db.add(user)
        db.commit()
        db.refresh(user)
    if user.is_blocked:
        raise HTTPException(403, "Account is blocked")
    uid = str(user.id)
    key = settings.telegram_bot_token or "local-dev-session-key"
    token = uid + "." + hmac.new(key.encode(), uid.encode(), hashlib.sha256).hexdigest()
    return {"access_token": token, "token_type": "bearer", "user": {"id": user.id, "telegram_id": user.telegram_id, "first_name": user.first_name, "username": user.username}}


@app.get("/api/v1/auth/me")
def me(user: User = Depends(user_auth)):
    return {"id": user.id, "telegram_id": user.telegram_id, "username": user.username, "first_name": user.first_name, "last_name": user.last_name, "created_at": user.created_at.isoformat()}


@app.get("/api/v1/currencies")
def currencies(db: Session = Depends(get_db)):
    directions = db.scalars(select(Direction).where(Direction.is_active.is_(True))).all()
    return sorted({c for d in directions for c in (d.from_code, d.to_code) if c in SUPPORTED_CURRENCIES})


@app.get("/api/v1/rates")
def rates(db: Session = Depends(get_db)):
    return [direction_dict(d) for d in db.scalars(select(Direction).order_by(Direction.id)).all() if d.from_code in SUPPORTED_CURRENCIES and d.to_code in SUPPORTED_CURRENCIES]


@app.post("/api/v1/quote")
def make_quote(data: QuoteInput, db: Session = Depends(get_db)):
    d = db.get(Direction, data.direction_id)
    if not d:
        raise HTTPException(404, "Exchange direction not found")
    return quote(d, data.amount)


@app.post("/api/v1/exchange-requests")
def create_request(data: RequestCreate, db: Session = Depends(get_db), user: User = Depends(user_auth)):
    previous = db.scalar(select(ExchangeRequest).where(ExchangeRequest.user_id == user.id, ExchangeRequest.idempotency_key == data.idempotency_key))
    if previous:
        return request_dict(previous)
    d = db.get(Direction, data.direction_id)
    if not d:
        raise HTTPException(404, "Exchange direction not found")
    q = quote(d, data.amount)
    req = ExchangeRequest(request_number=f"EX-{datetime.now(timezone.utc):%y%m%d}-{secrets.token_hex(3).upper()}", user_id=user.id, direction_id=d.id, from_code=d.from_code, to_code=d.to_code, from_amount=data.amount, to_amount=Decimal(q["receive_amount"]), applied_rate=d.rate, commission_amount=Decimal(q["commission_amount"]), user_note=data.user_note, idempotency_key=data.idempotency_key)
    db.add(req)
    db.commit()
    db.refresh(req)
    db.add(RequestStatusHistory(request_id=req.id, old_status=None, new_status="PENDING", changed_by_type="system", comment="Request created"))
    db.commit()
    return request_dict(req)


def request_dict(r: ExchangeRequest):
    return {"id": r.id, "request_number": r.request_number, "user_id": r.user_id, "direction_id": r.direction_id, "from_code": r.from_code, "to_code": r.to_code, "from_amount": str(r.from_amount), "to_amount": str(r.to_amount), "applied_rate": str(r.applied_rate), "commission_amount": str(r.commission_amount), "status": r.status, "user_note": r.user_note, "admin_note": r.admin_note, "created_at": r.created_at.isoformat(), "updated_at": r.updated_at.isoformat(), "completed_at": r.completed_at.isoformat() if r.completed_at else None}


@app.get("/api/v1/exchange-requests")
def my_requests(offset: int = 0, limit: int = 50, status: str | None = None, db: Session = Depends(get_db), user: User = Depends(user_auth)):
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(400, "limit must be 1..100 and offset must be non-negative")
    query = select(ExchangeRequest).where(ExchangeRequest.user_id == user.id)
    if status:
        if status not in STATUSES:
            raise HTTPException(400, "Unknown request status")
        query = query.where(ExchangeRequest.status == status)
    return [request_dict(r) for r in db.scalars(query.order_by(ExchangeRequest.created_at.desc()).offset(offset).limit(limit)).all()]


def status_history(request_id: int, db: Session):
    return [{"old_status": h.old_status, "new_status": h.new_status, "changed_by_type": h.changed_by_type, "comment": h.comment, "created_at": h.created_at.isoformat()} for h in db.scalars(select(RequestStatusHistory).where(RequestStatusHistory.request_id == request_id).order_by(RequestStatusHistory.created_at)).all()]


@app.get("/api/v1/exchange-requests/{request_id}")
def request_details(request_id: int, db: Session = Depends(get_db), user: User = Depends(user_auth)):
    r = db.get(ExchangeRequest, request_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Request not found")
    return {**request_dict(r), "history": status_history(request_id, db)}


@app.post("/api/v1/exchange-requests/{request_id}/cancel")
def cancel_request(request_id: int, db: Session = Depends(get_db), user: User = Depends(user_auth)):
    r = db.get(ExchangeRequest, request_id)
    if not r or r.user_id != user.id:
        raise HTTPException(404, "Request not found")
    if "CANCELLED" not in TRANSITIONS[r.status]:
        raise HTTPException(400, "This request can no longer be cancelled")
    old = r.status
    r.status = "CANCELLED"
    db.add(RequestStatusHistory(request_id=r.id, old_status=old, new_status="CANCELLED", changed_by_type="user", changed_by_id=str(user.id)))
    db.commit()
    return request_dict(r)


@app.get("/api/v1/admin/dashboard", dependencies=[Depends(admin_auth)])
def dashboard(db: Session = Depends(get_db)):
    total = db.scalar(select(func.count()).select_from(ExchangeRequest)) or 0
    completed = db.scalar(select(func.count()).select_from(ExchangeRequest).where(ExchangeRequest.status == "COMPLETED")) or 0
    volume = db.scalar(select(func.sum(ExchangeRequest.from_amount)).where(ExchangeRequest.status == "COMPLETED")) or 0
    return {"users": db.scalar(select(func.count()).select_from(User)) or 0, "requests": total, "active": db.scalar(select(func.count()).select_from(ExchangeRequest).where(ExchangeRequest.status.in_(["PENDING", "REVIEWING", "WAITING_PAYMENT", "PAYMENT_REVIEW", "PROCESSING"]))) or 0, "completed": completed, "volume": str(volume)}


@app.get("/api/v1/admin/requests", dependencies=[Depends(admin_auth)])
def all_requests(offset: int = 0, limit: int = 50, status: str | None = None, search: str | None = None, db: Session = Depends(get_db)):
    if limit < 1 or limit > 100 or offset < 0:
        raise HTTPException(400, "limit must be 1..100 and offset must be non-negative")
    query = select(ExchangeRequest)
    if status:
        if status not in STATUSES:
            raise HTTPException(400, "Unknown request status")
        query = query.where(ExchangeRequest.status == status)
    if search:
        query = query.where(ExchangeRequest.request_number.ilike(f"%{search[:80]}%"))
    return [request_dict(r) for r in db.scalars(query.order_by(ExchangeRequest.created_at.desc()).offset(offset).limit(limit)).all()]


@app.get("/api/v1/admin/requests/{request_id}", dependencies=[Depends(admin_auth)])
def admin_request_details(request_id: int, db: Session = Depends(get_db)):
    r = db.get(ExchangeRequest, request_id)
    if not r:
        raise HTTPException(404, "Request not found")
    return {**request_dict(r), "history": status_history(request_id, db)}


@app.get("/api/v1/admin/requests/{request_id}/history", dependencies=[Depends(admin_auth)])
def admin_request_history(request_id: int, db: Session = Depends(get_db)):
    if not db.get(ExchangeRequest, request_id):
        raise HTTPException(404, "Request not found")
    return status_history(request_id, db)


@app.patch("/api/v1/admin/requests/{request_id}/status", dependencies=[Depends(admin_auth)])
def update_status(request_id: int, data: StatusUpdate, db: Session = Depends(get_db)):
    r = db.get(ExchangeRequest, request_id)
    if not r:
        raise HTTPException(404, "Request not found")
    if data.status not in TRANSITIONS[r.status]:
        raise HTTPException(400, f"Status transition {r.status} → {data.status} is not allowed")
    if data.status == "COMPLETED" and not data.comment:
        raise HTTPException(400, "A completion confirmation comment is required")
    old = r.status
    r.status, r.admin_note = data.status, data.comment
    if data.status == "COMPLETED":
        r.completed_at = datetime.now(timezone.utc)
    db.add(RequestStatusHistory(request_id=r.id, old_status=old, new_status=data.status, changed_by_type="admin", changed_by_id="admin-token", comment=data.comment))
    db.add(AuditLog(action="status_changed", entity_type="exchange_request", entity_id=str(r.id), details=json.dumps({"old": old, "new": data.status, "comment": data.comment})))
    db.commit()
    return request_dict(r)


@app.get("/api/v1/admin/rates", dependencies=[Depends(admin_auth)])
def admin_rates(db: Session = Depends(get_db)):
    return rates(db)


@app.post("/api/v1/admin/rates", dependencies=[Depends(admin_auth)])
def create_direction(data: DirectionInput, db: Session = Depends(get_db)):
    d = Direction(**data.model_dump())
    db.add(d)
    db.flush()
    db.add(AuditLog(action="direction_created", entity_type="direction", entity_id=str(d.id), details=json.dumps(data.model_dump(), default=str)))
    db.commit()
    db.refresh(d)
    return direction_dict(d)


@app.patch("/api/v1/admin/rates/{direction_id}", dependencies=[Depends(admin_auth)])
def update_direction(direction_id: int, data: DirectionInput, db: Session = Depends(get_db)):
    d = db.get(Direction, direction_id)
    if not d:
        raise HTTPException(404, "Direction not found")
    old = direction_dict(d)
    if d.rate != data.rate:
        db.add(RateHistory(direction_id=d.id, old_rate=d.rate, new_rate=data.rate))
    for key, value in data.model_dump().items():
        setattr(d, key, value)
    db.add(AuditLog(action="direction_updated", entity_type="direction", entity_id=str(d.id), details=json.dumps({"old": old, "new": data.model_dump()}, default=str)))
    db.commit()
    db.refresh(d)
    return direction_dict(d)


@app.get("/api/v1/admin/rates/{direction_id}/history", dependencies=[Depends(admin_auth)])
def rate_history(direction_id: int, db: Session = Depends(get_db)):
    if not db.get(Direction, direction_id):
        raise HTTPException(404, "Direction not found")
    return [{"old_rate": str(x.old_rate), "new_rate": str(x.new_rate), "changed_by": x.changed_by, "created_at": x.created_at.isoformat()} for x in db.scalars(select(RateHistory).where(RateHistory.direction_id == direction_id).order_by(RateHistory.created_at.desc())).all()]


@app.get("/api/v1/admin/audit-logs", dependencies=[Depends(admin_auth)])
def audit_logs(db: Session = Depends(get_db)):
    return [{"id": x.id, "action": x.action, "entity_type": x.entity_type, "entity_id": x.entity_id, "details": x.details, "created_at": x.created_at.isoformat()} for x in db.scalars(select(AuditLog).order_by(AuditLog.created_at.desc()).limit(300)).all()]


def seed():
    with Session(engine) as db:
        defaults = [
            ("USD", "UZS", "12650", "10", "10000"), ("UZS", "USD", "0.0000789", "100000", "100000000"),
            ("RUB", "UZS", "138", "1000", "1000000"), ("UZS", "RUB", "0.0071", "100000", "100000000"),
            ("KZT", "UZS", "28.5", "1000", "10000000"), ("UZS", "KZT", "0.03508", "100000", "100000000"),
        ]
        existing = {(d.from_code, d.to_code) for d in db.scalars(select(Direction)).all()}
        for from_code, to_code, rate, minimum, maximum in defaults:
            if (from_code, to_code) not in existing:
                db.add(Direction(from_code=from_code, to_code=to_code, rate=Decimal(rate), commission_percent=Decimal("0.5"), min_amount=Decimal(minimum), max_amount=Decimal(maximum)))
        db.commit()


seed()
