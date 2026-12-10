from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.core.rbac import PermissionCode
from app.core.security import hash_password
from app.models.identity import Role, RolePermission, User
from app.models.parties import IntegrationConnection
from app.schemas.common import CompanySettingsUpdate, IntegrationConfigureRequest, TeamMemberCreateRequest
from app.services.integrations import ExternalConnectorService
from app.services.ledger import record_audit

router = APIRouter(prefix="/api/companies", tags=["Company & RBAC"])


@router.get("")
def get_current_company(ctx: AuthContext = Depends(require_permission(PermissionCode.COMPANY_VIEW.value))):
    c = ctx.company
    return {
        "id": c.id,
        "name": c.name,
        "registration_number": c.registration_number,
        "tax_id": c.tax_id,
        "industry": c.industry,
        "country": c.country,
        "currency": c.currency,
        "financial_year_start_month": c.financial_year_start_month,
        "tax_regime": c.tax_regime,
        "employee_count_est": c.employee_count_est,
        "customer_count_est": c.customer_count_est,
        "supplier_count_est": c.supplier_count_est,
    }


@router.put("/{company_id}/settings")
def update_company_settings(
    company_id: str,
    payload: CompanySettingsUpdate,
    ctx: AuthContext = Depends(require_permission(PermissionCode.COMPANY_MANAGE.value)),
    db: Session = Depends(get_db),
):
    if company_id != ctx.company.id:
        raise HTTPException(status_code=403, detail="Tenant isolation violation: cannot access another company")
    for field, val in payload.model_dump(exclude_none=True).items():
        setattr(ctx.company, field, val)
    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="company.settings_updated",
        entity_type="company",
        entity_id=ctx.company.id,
        details=payload.model_dump(exclude_none=True),
    )
    db.commit()
    return {"status": "updated", "company_id": ctx.company.id}


@router.get("/roles")
def list_roles(
    ctx: AuthContext = Depends(require_permission(PermissionCode.USERS_MANAGE.value)),
    db: Session = Depends(get_db),
):
    roles = db.scalars(select(Role).where(Role.company_id == ctx.company.id)).all()
    out = []
    for r in roles:
        perms = list(db.scalars(select(RolePermission.permission_code).where(RolePermission.role_id == r.id)).all())
        out.append({"id": r.id, "code": r.code, "name": r.name, "description": r.description, "permissions": perms})
    return out


@router.get("/team")
def list_team(
    ctx: AuthContext = Depends(require_permission(PermissionCode.USERS_MANAGE.value)),
    db: Session = Depends(get_db),
):
    users = db.scalars(select(User).where(User.company_id == ctx.company.id)).all()
    roles = {r.id: r for r in db.scalars(select(Role).where(Role.company_id == ctx.company.id)).all()}
    return [
        {
            "id": u.id,
            "full_name": u.full_name,
            "email": u.email,
            "role_code": roles[u.role_id].code if u.role_id in roles else "unknown",
            "role_name": roles[u.role_id].name if u.role_id in roles else "Unknown",
            "is_active": u.is_active,
            "mfa_enabled": u.mfa_enabled,
        }
        for u in users
    ]


@router.post("/team", status_code=201)
def add_team_member(
    payload: TeamMemberCreateRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.USERS_MANAGE.value)),
    db: Session = Depends(get_db),
):
    if db.scalar(select(User).where(User.email == payload.email.lower().strip())):
        raise HTTPException(status_code=400, detail="Email already exists")
    role = db.scalar(select(Role).where(Role.company_id == ctx.company.id, Role.code == payload.role_code))
    if not role:
        raise HTTPException(status_code=400, detail="Invalid role_code")

    user = User(
        company_id=ctx.company.id,
        role_id=role.id,
        full_name=payload.full_name.strip(),
        email=payload.email.lower().strip(),
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.flush()
    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="user.created",
        entity_type="user",
        entity_id=user.id,
        details={"email": user.email, "role_code": role.code},
    )
    db.commit()
    return {"id": user.id, "full_name": user.full_name, "email": user.email, "role_code": role.code}


@router.get("/integrations")
def list_integrations(
    ctx: AuthContext = Depends(require_permission(PermissionCode.COMPANY_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(IntegrationConnection).where(IntegrationConnection.company_id == ctx.company.id)
    ).all()
    return [
        {
            "id": r.id,
            "category": r.category,
            "provider_name": r.provider_name,
            "mode": r.mode,
            "status": r.status,
            "config_metadata": r.config_metadata,
        }
        for r in rows
    ]


@router.post("/integrations/{integration_id}/configure")
def configure_integration(
    integration_id: str,
    payload: IntegrationConfigureRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.COMPANY_MANAGE.value)),
    db: Session = Depends(get_db),
):
    conn = db.get(IntegrationConnection, integration_id)
    if not conn or conn.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Integration not found")
    if payload.mode not in ("sandbox", "live"):
        raise HTTPException(status_code=400, detail="mode must be 'sandbox' or 'live'")

    conn.mode = payload.mode
    if payload.provider_name:
        conn.provider_name = payload.provider_name
    probe = ExternalConnectorService.probe_connector(conn.category, conn.provider_name, payload.mode)
    conn.status = "live_configured" if probe["mode"] == "live" else "sandbox_active"
    # Never store raw secrets in config_metadata
    safe_meta = {k: v for k, v in payload.metadata.items() if not any(s in k.lower() for s in ("secret", "token", "password", "key"))}
    conn.config_metadata = {**safe_meta, "last_probe": probe}

    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="integration.configured",
        entity_type="integration_connection",
        entity_id=conn.id,
        details={"category": conn.category, "mode": conn.mode, "status": conn.status},
    )
    db.commit()
    return {"id": conn.id, "mode": conn.mode, "status": conn.status, "probe": probe}


@router.post("/integrations/{integration_id}/sync-test")
def test_integration_connector(
    integration_id: str,
    ctx: AuthContext = Depends(require_permission(PermissionCode.COMPANY_VIEW.value)),
    db: Session = Depends(get_db),
):
    conn = db.get(IntegrationConnection, integration_id)
    if not conn or conn.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Integration not found")
    return ExternalConnectorService.probe_connector(conn.category, conn.provider_name, conn.mode)
