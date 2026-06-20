from __future__ import annotations

from typing import Optional

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field

from .database import connect, init_db
from .service import LoyaltyError, LoyaltyService


app = FastAPI(title="Loyalty Points Engine", version="1.0.0")
conn = connect()
init_db(conn)


class EventRequest(BaseModel):
    event_id: str = Field(..., examples=["evt_1001"])
    user_id: str = Field(..., examples=["user_42"])
    event_type: str = Field(..., examples=["deposit"])
    amount: float = Field(..., ge=0, examples=[250])
    timestamp: str = Field(..., examples=["2026-06-20T10:30:00Z"])


class RedemptionRequest(BaseModel):
    user_id: str = Field(..., examples=["user_42"])
    reward_id: str = Field(..., examples=["coffee"])
    redemption_id: Optional[str] = Field(None, examples=["red_1001"])


def get_service() -> LoyaltyService:
    return LoyaltyService(conn)


def handle_loyalty_error(exc: LoyaltyError) -> HTTPException:
    return HTTPException(status_code=exc.status_code, detail=str(exc))


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/events")
def ingest_event(payload: EventRequest, service: LoyaltyService = Depends(get_service)) -> dict:
    try:
        return service.ingest_event(**payload.model_dump())
    except LoyaltyError as exc:
        raise handle_loyalty_error(exc) from exc


@app.post("/redemptions")
def redeem(payload: RedemptionRequest, service: LoyaltyService = Depends(get_service)) -> dict:
    try:
        return service.redeem(**payload.model_dump())
    except LoyaltyError as exc:
        raise handle_loyalty_error(exc) from exc


@app.post("/events/{event_id}/reverse")
def reverse_event(event_id: str, service: LoyaltyService = Depends(get_service)) -> dict:
    try:
        return service.reverse_event(event_id)
    except LoyaltyError as exc:
        raise handle_loyalty_error(exc) from exc


@app.get("/users/{user_id}/balance")
def get_balance(user_id: str, service: LoyaltyService = Depends(get_service)) -> dict[str, int | str]:
    return {"user_id": user_id, "balance": service.get_balance(user_id)}


@app.get("/users/{user_id}/ledger")
def get_ledger(user_id: str, service: LoyaltyService = Depends(get_service)) -> dict:
    return {"user_id": user_id, "entries": service.get_ledger(user_id)}


@app.get("/rewards")
def list_rewards(service: LoyaltyService = Depends(get_service)) -> dict:
    return {"rewards": service.list_rewards()}

