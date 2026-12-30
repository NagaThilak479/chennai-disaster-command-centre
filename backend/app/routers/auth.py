from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Operator
from app.schemas import OfficerLoginRequest, OfficerLoginResponse, OperatorSchema
from app.services.auth_service import create_officer_token, require_officer, verify_secret

router = APIRouter(prefix="/api/v1/auth", tags=["Officer Authentication"])


@router.post("/login", response_model=OfficerLoginResponse)
def officer_login(payload: OfficerLoginRequest, db: Session = Depends(get_db)):
    badge = payload.badge_number.strip().upper()
    operator = (
        db.query(Operator)
        .filter(Operator.badge_number == badge, Operator.status == "ACTIVE")
        .first()
    )
    if not operator or not verify_secret(payload.pin, operator.pin_hash):
        raise HTTPException(status_code=401, detail="Invalid officer badge number or PIN.")

    token = create_officer_token(operator)
    return OfficerLoginResponse(
        access_token=token,
        token_type="bearer",
        operator=OperatorSchema.model_validate(operator),
    )


@router.get("/me", response_model=OperatorSchema)
def get_current_officer(officer: Operator = Depends(require_officer)):
    return officer
