from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import AuthContext, require_permission
from app.core.database import get_db
from app.core.rbac import PermissionCode
from app.models.ai import Conversation, DomainEvent, Message
from app.models.finance import ApprovalRequest
from app.models.identity import AuditLog, Notification
from app.schemas.common import AIChatRequest
from app.services.agent_registry import run_all_agent_diagnostics
from app.services.orchestrator import CentralFinanceOrchestrator

router = APIRouter(prefix="/api/ai", tags=["Unified AI Orchestrator & Governance"])


@router.post("/chat")
def ai_chat(
    payload: AIChatRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.AI_CHAT_USE.value)),
    db: Session = Depends(get_db),
):
    conv = None
    if payload.conversation_id:
        conv = db.get(Conversation, payload.conversation_id)
        if not conv or conv.company_id != ctx.company.id or conv.user_id != ctx.user.id:
            raise HTTPException(status_code=404, detail="Conversation not found")
    if not conv:
        conv = Conversation(
            company_id=ctx.company.id,
            user_id=ctx.user.id,
            title=payload.message[:60],
            context_module=payload.context_module,
        )
        db.add(conv)
        db.flush()

    db.add(Message(company_id=ctx.company.id, conversation_id=conv.id, role="user", content=payload.message))

    res = CentralFinanceOrchestrator.answer_user_query(
        db,
        company_id=ctx.company.id,
        currency=ctx.company.currency,
        user_permissions=ctx.permissions,
        prompt=payload.message,
    )

    db.add(
        Message(
            company_id=ctx.company.id,
            conversation_id=conv.id,
            role="assistant",
            content=res["reply"],
            tool_calls_json=res["tool_calls"],
        )
    )
    db.commit()
    return {
        "conversation_id": conv.id,
        "reply": res["reply"],
        "tool_calls": res["tool_calls"],
        "proposed_action": res["proposed_action"],
    }


@router.post("/recovery")
def ai_recovery_query(
    payload: AIChatRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.RECOVERY_VIEW.value)),
    db: Session = Depends(get_db),
):
    return ai_chat(AIChatRequest(message=payload.message, context_module="recovery"), ctx, db)


@router.post("/finance")
def ai_finance_query(
    payload: AIChatRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.FINANCE_DASHBOARD_VIEW.value)),
    db: Session = Depends(get_db),
):
    return ai_chat(AIChatRequest(message=payload.message, context_module="finance"), ctx, db)


@router.post("/reports")
def ai_reports_query(
    payload: AIChatRequest,
    ctx: AuthContext = Depends(require_permission(PermissionCode.REPORTS_VIEW.value)),
    db: Session = Depends(get_db),
):
    return ai_chat(AIChatRequest(message=payload.message, context_module="reports"), ctx, db)


@router.get("/events")
def list_domain_events(
    ctx: AuthContext = Depends(require_permission(PermissionCode.COMPANY_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(DomainEvent).where(DomainEvent.company_id == ctx.company.id).order_by(DomainEvent.created_at.desc()).limit(40)
    ).all()
    return [
        {
            "id": e.id,
            "event_name": e.event_name,
            "source_module": e.source_module,
            "entity_type": e.entity_type,
            "entity_id": e.entity_id,
            "payload": e.payload_json,
            "created_at": e.created_at.isoformat(),
        }
        for e in rows
    ]


@router.get("/notifications")
def list_notifications(
    ctx: AuthContext = Depends(require_permission(PermissionCode.COMPANY_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(Notification).where(Notification.company_id == ctx.company.id).order_by(Notification.created_at.desc()).limit(40)
    ).all()
    return [
        {
            "id": n.id,
            "module": n.module,
            "severity": n.severity,
            "title": n.title,
            "message": n.message,
            "is_read": n.is_read,
            "created_at": n.created_at.isoformat(),
        }
        for n in rows
    ]


@router.post("/notifications/{notif_id}/read")
def mark_notification_read(
    notif_id: str,
    ctx: AuthContext = Depends(require_permission(PermissionCode.COMPANY_VIEW.value)),
    db: Session = Depends(get_db),
):
    n = db.get(Notification, notif_id)
    if not n or n.company_id != ctx.company.id:
        raise HTTPException(status_code=404, detail="Notification not found")
    n.is_read = True
    db.commit()
    return {"status": "read"}


@router.get("/approvals")
def list_approvals(
    ctx: AuthContext = Depends(require_permission(PermissionCode.COMPANY_VIEW.value)),
    db: Session = Depends(get_db),
):
    allowed_approval_perms = {
        PermissionCode.FINANCE_DASHBOARD_VIEW.value,
        PermissionCode.RECOVERY_VIEW.value,
        PermissionCode.PAYMENTS_PREPARE.value,
        PermissionCode.PAYMENTS_APPROVE.value,
        PermissionCode.PAYMENTS_EXECUTE.value,
    }
    if not (ctx.permissions & allowed_approval_perms):
        raise HTTPException(status_code=403, detail="Insufficient permissions to view financial approvals")
    rows = db.scalars(
        select(ApprovalRequest).where(ApprovalRequest.company_id == ctx.company.id).order_by(ApprovalRequest.created_at.desc())
    ).all()
    return [
        {
            "id": a.id,
            "request_type": a.request_type,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "title": a.title,
            "summary": a.summary,
            "amount": str(a.amount) if a.amount is not None else None,
            "requested_by_agent": a.requested_by_agent,
            "status": a.status,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.get("/audit-logs")
def list_audit_logs(
    ctx: AuthContext = Depends(require_permission(PermissionCode.AUDIT_VIEW.value)),
    db: Session = Depends(get_db),
):
    rows = db.scalars(
        select(AuditLog).where(AuditLog.company_id == ctx.company.id).order_by(AuditLog.created_at.desc()).limit(60)
    ).all()
    return [
        {
            "id": a.id,
            "actor_type": a.actor_type,
            "action": a.action,
            "entity_type": a.entity_type,
            "entity_id": a.entity_id,
            "details": a.details_json,
            "created_at": a.created_at.isoformat(),
        }
        for a in rows
    ]


@router.get("/agents")
@router.post("/agents/diagnostics")
def get_agent_diagnostics(
    ctx: AuthContext = Depends(require_permission(PermissionCode.COMPANY_VIEW.value)),
    db: Session = Depends(get_db),
):
    return run_all_agent_diagnostics(
        db,
        company_id=ctx.company.id,
        currency=ctx.company.currency,
        user_permissions=ctx.permissions,
    )
