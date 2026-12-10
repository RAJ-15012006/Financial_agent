from dataclasses import dataclass
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models.identity import Company, Role, RolePermission, User


bearer_scheme = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    company: Company
    role: Role
    permissions: set[str]


def get_auth_context(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> AuthContext:
    if not credentials:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    try:
        payload = decode_access_token(credentials.credentials)
    except Exception:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")

    user_id = payload.get("sub")
    if not user_id:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token subject")

    user = db.get(User, user_id)
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="User inactive or not found")

    company = db.get(Company, user.company_id)
    role = db.get(Role, user.role_id)
    if not company or not role:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Workspace or role invalid")

    perms = set(
        db.scalars(select(RolePermission.permission_code).where(RolePermission.role_id == role.id)).all()
    )
    return AuthContext(user=user, company=company, role=role, permissions=perms)


def require_permission(*required_permissions: str):
    def _checker(ctx: AuthContext = Depends(get_auth_context)) -> AuthContext:
        for perm in required_permissions:
            if perm not in ctx.permissions:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Permission denied: requires '{perm}'",
                )
        return ctx

    return _checker
