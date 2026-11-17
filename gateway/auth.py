import os
from datetime import datetime, timedelta, timezone
from fastapi import Depends, HTTPException, status
from fastapi.security import OAuth2PasswordBearer
from jose import JWTError, jwt
import bcrypt
from dotenv import load_dotenv

load_dotenv()

SECRET_KEY = os.getenv("JWT_SECRET_KEY", "vigilguard_enterprise_secure_secret_key_2026_998877")
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24  # 24 hours

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/v1/auth/token")

# Pre-hashed passwords using bcrypt directly
MOCK_USERS_DB = {
    "vigilguard_admin": {
        "username": "vigilguard_admin",
        "hashed_password": bcrypt.hashpw("enterprise_secure_pass_2026".encode('utf-8'), bcrypt.gensalt()).decode('utf-8'),
        "role": "ADMIN",
    },
    "service_client": {
        "username": "service_client",
        "hashed_password": bcrypt.hashpw("gateway_client_pass_2026".encode('utf-8'), bcrypt.gensalt()).decode('utf-8'),
        "role": "INGRESS_SERVICE",
    },
}


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return bcrypt.checkpw(plain_password.encode('utf-8'), hashed_password.encode('utf-8'))


def create_access_token(data: dict, expires_delta: timedelta | None = None):
    to_encode = data.copy()
    expire = datetime.now(timezone.utc) + (expires_delta or timedelta(minutes=15))
    to_encode.update({"exp": expire})
    return jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)


async def get_current_user(token: str = Depends(oauth2_scheme)):
    credentials_exception = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        username: str = payload.get("sub")
        if username is None:
            raise credentials_exception
    except JWTError:
        raise credentials_exception

    user = MOCK_USERS_DB.get(username)
    if user is None:
        raise credentials_exception
    return user