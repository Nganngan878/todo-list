from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.security import create_access_token, hash_password, verify_password
from app.models.todo import User, UserRole
from app.schema.auth import RegisterRequest


def register_user(db: Session, request: RegisterRequest):
    existing_user = (
        db.query(User)
        .filter((User.email == request.email) | (User.username == request.username))
        .first()
    )
    if existing_user:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email or username already registered",
        )

    user = User(
        username=request.username,
        email=request.email,
        password_hash=hash_password(request.password),
        role=UserRole.USER.value,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Email or username already registered",
        ) from exc
    db.refresh(user)
    return user


def authenticate_user(db: Session, username_or_email: str, password: str):
    if len(password.encode("utf-8")) > 72:
        return None

    user = (
        db.query(User)
        .filter(
            (User.email == username_or_email)
            | (User.username == username_or_email)
        )
        .first()
    )
    if (
        user is None
        or not user.is_active
        or not verify_password(password, user.password_hash)
    ):
        return None
    return user


def create_user_token(user: User) -> str:
    if user.id is None:
        raise RuntimeError("Cannot issue an access token for an unsaved user.")
    return create_access_token(subject=user.id)


def login_user(db: Session, username_or_email: str, password: str):
    user = authenticate_user(db, username_or_email, password)
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = create_user_token(user)
    return {"access_token": token, "token_type": "bearer"}
