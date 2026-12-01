from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import OAuth2PasswordRequestForm
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.database.todo import get_db
from app.models.todo import User
from app.schema.auth import RegisterRequest, LoginRequest, TokenResponse
from app.schema.user import UserPublic
from app.services import auth as auth_service


router = APIRouter(prefix="/auth", tags=["Auth"])


@router.post(
    "/register",
    response_model=UserPublic,
    status_code=status.HTTP_201_CREATED,
)
def register_user(request: RegisterRequest, db: Session = Depends(get_db)):
    return auth_service.register_user(db, request)


@router.post("/login", response_model=TokenResponse)
def login_user(request: LoginRequest, db: Session = Depends(get_db)):
    return auth_service.login_user(db, request.email, request.password)


@router.post("/token", response_model=TokenResponse)
def issue_token(
    form_data: OAuth2PasswordRequestForm = Depends(),
    db: Session = Depends(get_db),
):
    return auth_service.login_user(db, form_data.username, form_data.password)


@router.get("/me", response_model=UserPublic)
def get_my_profile(current_user: User = Depends(get_current_user)):
    return current_user
