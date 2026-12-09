from datetime import datetime, timedelta
from typing import Optional
from jose import JWTError, jwt
import bcrypt
from sqlalchemy.orm import Session
from app.models import Employee
import os

from app.core.config import get_settings

_settings = get_settings()
SECRET_KEY = _settings.secret_key
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = _settings.access_token_expire_minutes


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a password against a hash"""
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))


def get_password_hash(password: str) -> str:
    """Hash a password"""
    salt = bcrypt.gensalt()
    hashed = bcrypt.hashpw(password.encode('utf-8'), salt)
    return hashed.decode('utf-8')


def create_access_token(data: dict, expires_delta: Optional[timedelta] = None):
    """Create a JWT access token"""
    to_encode = data.copy()
    if expires_delta:
        expire = datetime.utcnow() + expires_delta
    else:
        expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt


def verify_token(token: str) -> Optional[dict]:
    """Verify a JWT token and return the payload"""
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except JWTError:
        return None


def normalize_phone(phone: Optional[str]) -> Optional[str]:
    """Bangladesh mobile numbers to the local 11-digit form: +8801712345678 / 8801712345678 -> 01712345678."""
    if not phone:
        return None
    digits = "".join(ch for ch in str(phone) if ch.isdigit())
    if not digits:
        return None
    if digits.startswith("880") and len(digits) == 13:
        digits = digits[2:]
    return digits


def find_user_by_identifier(db: Session, identifier: str) -> Optional[Employee]:
    """Find a login user by email (contains '@') or phone number. Ambiguous phone matches return None."""
    from sqlalchemy import func

    identifier = (identifier or "").strip()
    if not identifier:
        return None
    if "@" in identifier:
        return db.query(Employee).filter(func.lower(Employee.email) == identifier.lower()).first()
    wanted = normalize_phone(identifier)
    if not wanted:
        return None
    matches = [
        e for e in db.query(Employee).filter(Employee.phone.isnot(None)).all()
        if normalize_phone(e.phone) == wanted
    ]
    return matches[0] if len(matches) == 1 else None


def authenticate_user(db: Session, email: str, password: str) -> Optional[Employee]:
    """Authenticate a user by email or phone number and password"""
    user = find_user_by_identifier(db, email)
    if not user:
        return None
    if not user.hashed_password:
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user

