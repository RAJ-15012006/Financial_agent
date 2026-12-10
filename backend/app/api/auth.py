from datetime import datetime, timezone
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, get_auth_context
from app.core.database import get_db
from app.core.rbac import ROLE_DEFINITIONS, RoleCode
from app.core.security import (
    create_access_token,
    generate_totp_secret,
    get_totp_uri,
    hash_password,
    verify_password,
    verify_totp_code,
)
from app.models.identity import Company, Role, RolePermission, User
from app.models.parties import BankAccount, IntegrationConnection
from app.schemas.common import LoginRequest, MfaVerifyRequest, RegisterCompanyRequest
from app.services.ledger import record_audit

router = APIRouter(prefix="/api/auth", tags=["Authentication"])


def provision_company_roles(db: Session, company_id: str) -> dict[str, Role]:
    roles_by_code: dict[str, Role] = {}
    for code, info in ROLE_DEFINITIONS.items():
        role = Role(
            company_id=company_id,
            code=code.value,
            name=info["name"],
            description=info["description"],
            is_system=True,
        )
        db.add(role)
        db.flush()
        for perm_code in info["permissions"]:
            db.add(RolePermission(role_id=role.id, permission_code=perm_code))
        roles_by_code[code.value] = role
    return roles_by_code


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register_company(payload: RegisterCompanyRequest, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == payload.owner_email.lower().strip()))
    if existing:
        raise HTTPException(status_code=400, detail="Email is already registered")

    company = Company(
        name=payload.company_name.strip(),
        registration_number=payload.registration_number,
        tax_id=payload.tax_id,
        industry=payload.industry,
        country=payload.country,
        currency=payload.currency,
        financial_year_start_month=payload.financial_year_start_month,
        tax_regime=payload.tax_regime,
    )
    db.add(company)
    db.flush()

    roles = provision_company_roles(db, company.id)
    owner_role = roles[RoleCode.OWNER.value]

    user = User(
        company_id=company.id,
        role_id=owner_role.id,
        full_name=payload.owner_name.strip(),
        email=payload.owner_email.lower().strip(),
        password_hash=hash_password(payload.password),
        last_login_at=datetime.now(timezone.utc),
    )
    db.add(user)
    db.flush()

    # Create default primary operating bank account (0 opening balance, sandbox mode)
    db.add(
        BankAccount(
            company_id=company.id,
            account_name="Primary Operating Account",
            bank_name="Configured Bank (Sandbox)",
            account_number_masked="XXXX-0001",
            currency=company.currency,
            opening_balance=0,
            verified_balance=0,
            is_primary=True,
            connection_mode="sandbox",
        )
    )

    for cat, prov in [
        ("email", "SMTP / SendGrid Adapter"),
        ("whatsapp", "WhatsApp Business Cloud API"),
        ("sms", "SMS Gateway Adapter"),
        ("banking", "Account Aggregator / Bank Feed"),
        ("payment", "Authorized Payment Gateway"),
    ]:
        db.add(
            IntegrationConnection(
                company_id=company.id,
                category=cat,
                provider_name=prov,
                mode="sandbox",
                status="sandbox_active",
            )
        )

    record_audit(
        db,
        company_id=company.id,
        user_id=user.id,
        action="company.registered",
        entity_type="company",
        entity_id=company.id,
        details={"company_name": company.name, "currency": company.currency},
    )
    db.commit()

    token = create_access_token({"sub": user.id, "company_id": company.id, "role": owner_role.code})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "role_code": owner_role.code,
            "role_name": owner_role.name,
            "company_id": company.id,
            "company_name": company.name,
            "currency": company.currency,
            "mfa_enabled": user.mfa_enabled,
            "permissions": ROLE_DEFINITIONS[RoleCode.OWNER]["permissions"],
        },
    }


@router.post("/login")
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.email == payload.email.lower().strip()))
    if not user or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account disabled")

    user.last_login_at = datetime.now(timezone.utc)
    company = db.get(Company, user.company_id)
    role = db.get(Role, user.role_id)
    perms = list(db.scalars(select(RolePermission.permission_code).where(RolePermission.role_id == role.id)).all())

    record_audit(
        db,
        company_id=company.id,
        user_id=user.id,
        action="auth.login",
        entity_type="user",
        entity_id=user.id,
        details={"role": role.code},
    )
    db.commit()

    token = create_access_token({"sub": user.id, "company_id": company.id, "role": role.code})
    return {
        "access_token": token,
        "token_type": "bearer",
        "user": {
            "id": user.id,
            "full_name": user.full_name,
            "email": user.email,
            "role_code": role.code,
            "role_name": role.name,
            "company_id": company.id,
            "company_name": company.name,
            "currency": company.currency,
            "mfa_enabled": user.mfa_enabled,
            "permissions": perms,
        },
    }


@router.post("/logout")
def logout(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="auth.logout",
        entity_type="user",
        entity_id=ctx.user.id,
    )
    db.commit()
    return {"status": "logged_out"}


@router.get("/me")
def get_me(ctx: AuthContext = Depends(get_auth_context)):
    return {
        "id": ctx.user.id,
        "full_name": ctx.user.full_name,
        "email": ctx.user.email,
        "role_code": ctx.role.code,
        "role_name": ctx.role.name,
        "company_id": ctx.company.id,
        "company_name": ctx.company.name,
        "currency": ctx.company.currency,
        "country": ctx.company.country,
        "tax_regime": ctx.company.tax_regime,
        "mfa_enabled": ctx.user.mfa_enabled,
        "permissions": sorted(ctx.permissions),
    }


@router.post("/mfa/setup")
def setup_mfa(ctx: AuthContext = Depends(get_auth_context), db: Session = Depends(get_db)):
    secret = generate_totp_secret()
    ctx.user.totp_secret = secret
    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="mfa.setup_initiated",
        entity_type="user",
        entity_id=ctx.user.id,
    )
    db.commit()
    return {
        "secret": secret,
        "otpauth_uri": get_totp_uri(secret, ctx.user.email),
        "mfa_enabled": ctx.user.mfa_enabled,
    }


@router.post("/mfa/enable")
def enable_mfa(
    payload: MfaVerifyRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    if not ctx.user.totp_secret:
        raise HTTPException(status_code=400, detail="Run /api/auth/mfa/setup first")
    if not verify_totp_code(ctx.user.totp_secret, payload.otp_code):
        raise HTTPException(status_code=400, detail="Invalid 6-digit TOTP code")
    ctx.user.mfa_enabled = True
    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="mfa.enabled",
        entity_type="user",
        entity_id=ctx.user.id,
    )
    db.commit()
    return {"mfa_enabled": True}


@router.post("/mfa/disable")
def disable_mfa(
    payload: MfaVerifyRequest,
    ctx: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
):
    if not ctx.user.mfa_enabled or not ctx.user.totp_secret:
        raise HTTPException(status_code=400, detail="MFA is not currently enabled")
    if not verify_totp_code(ctx.user.totp_secret, payload.otp_code):
        raise HTTPException(status_code=400, detail="Invalid 6-digit TOTP code")
    ctx.user.mfa_enabled = False
    ctx.user.totp_secret = None
    record_audit(
        db,
        company_id=ctx.company.id,
        user_id=ctx.user.id,
        action="mfa.disabled",
        entity_type="user",
        entity_id=ctx.user.id,
    )
    db.commit()
    return {"mfa_enabled": False}
