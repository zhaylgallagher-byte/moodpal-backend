from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Pengguna, Role
from app.security import decode_token

bearer = HTTPBearer(auto_error=False)


def get_current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> Pengguna:
    tidak_sah = HTTPException(
        status.HTTP_401_UNAUTHORIZED,
        "Token tidak valid atau sudah kedaluwarsa",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if cred is None:
        raise tidak_sah
    payload = decode_token(cred.credentials)
    if not payload:
        raise tidak_sah
    try:
        user_id = int(payload["sub"])
    except (KeyError, ValueError):
        raise tidak_sah
    user = db.get(Pengguna, user_id)
    if user is None or not user.aktif:
        raise tidak_sah
    return user


def require_role(*roles: Role):
    """Role dicek dari database (bukan dari isi token), jadi perubahan role langsung berlaku."""

    def checker(user: Pengguna = Depends(get_current_user)) -> Pengguna:
        if user.role not in roles:
            raise HTTPException(status.HTTP_403_FORBIDDEN, "Akses ditolak")
        return user

    return checker