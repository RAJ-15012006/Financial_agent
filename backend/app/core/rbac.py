from enum import Enum


class RoleCode(str, Enum):
    OWNER = "owner"
    FINANCE_MANAGER = "finance_manager"
    AR_EXECUTIVE = "ar_executive"
    AP_EXECUTIVE = "ap_executive"
    ACCOUNTANT = "accountant"
    PAYROLL_ADMIN = "payroll_admin"
    HR_LIMITED = "hr_limited"
    AUDITOR = "auditor"


class PermissionCode(str, Enum):
    # Company & RBAC
    COMPANY_VIEW = "company:view"
    COMPANY_MANAGE = "company:manage"
    USERS_MANAGE = "users:manage"
    AUDIT_VIEW = "audit:view"

    # Customers & AR & Recovery
    CUSTOMERS_VIEW = "customers:view"
    CUSTOMERS_WRITE = "customers:write"
    SALES_INVOICES_VIEW = "sales_invoices:view"
    SALES_INVOICES_WRITE = "sales_invoices:write"
    SALES_INVOICES_VALIDATE = "sales_invoices:validate"
    RECOVERY_VIEW = "recovery:view"
    RECOVERY_PREPARE = "recovery:prepare"
    RECOVERY_APPROVE_SEND = "recovery:approve_send"
    DISPUTES_MANAGE = "disputes:manage"

    # Suppliers & AP
    SUPPLIERS_VIEW = "suppliers:view"
    SUPPLIERS_WRITE = "suppliers:write"
    PURCHASE_INVOICES_VIEW = "purchase_invoices:view"
    PURCHASE_INVOICES_WRITE = "purchase_invoices:write"
    PAYMENTS_PREPARE = "payments:prepare"
    PAYMENTS_APPROVE = "payments:approve"
    PAYMENTS_EXECUTE = "payments:execute"

    # Finance Operations
    FINANCE_DASHBOARD_VIEW = "finance_dashboard:view"
    BANKING_VIEW = "banking:view"
    BANKING_RECONCILE = "banking:reconcile"
    EXPENSES_VIEW = "expenses:view"
    EXPENSES_WRITE = "expenses:write"
    CASHFLOW_VIEW = "cashflow:view"
    TAX_VIEW = "tax:view"
    TAX_MANAGE = "tax:manage"
    REPORTS_VIEW = "reports:view"

    # Payroll (strictly isolated from general company financials for HR_LIMITED)
    PAYROLL_VIEW = "payroll:view"
    PAYROLL_WRITE = "payroll:write"
    EMPLOYEES_VIEW = "employees:view"
    EMPLOYEES_WRITE = "employees:write"

    # AI Assistant
    AI_CHAT_USE = "ai:use"


ROLE_DEFINITIONS: dict[RoleCode, dict] = {
    RoleCode.OWNER: {
        "name": "Company Owner / Super Admin",
        "description": "Full platform control, permission assignment, and high-risk payment authorization.",
        "permissions": [p.value for p in PermissionCode],
    },
    RoleCode.FINANCE_MANAGER: {
        "name": "Finance Manager",
        "description": "Oversees AR, AP, reconciliation, cash flow, reporting, and workflow approvals.",
        "permissions": [
            PermissionCode.COMPANY_VIEW.value,
            PermissionCode.AUDIT_VIEW.value,
            PermissionCode.CUSTOMERS_VIEW.value,
            PermissionCode.CUSTOMERS_WRITE.value,
            PermissionCode.SALES_INVOICES_VIEW.value,
            PermissionCode.SALES_INVOICES_WRITE.value,
            PermissionCode.SALES_INVOICES_VALIDATE.value,
            PermissionCode.RECOVERY_VIEW.value,
            PermissionCode.RECOVERY_PREPARE.value,
            PermissionCode.RECOVERY_APPROVE_SEND.value,
            PermissionCode.DISPUTES_MANAGE.value,
            PermissionCode.SUPPLIERS_VIEW.value,
            PermissionCode.SUPPLIERS_WRITE.value,
            PermissionCode.PURCHASE_INVOICES_VIEW.value,
            PermissionCode.PURCHASE_INVOICES_WRITE.value,
            PermissionCode.PAYMENTS_PREPARE.value,
            PermissionCode.PAYMENTS_APPROVE.value,
            PermissionCode.PAYMENTS_EXECUTE.value,
            PermissionCode.FINANCE_DASHBOARD_VIEW.value,
            PermissionCode.BANKING_VIEW.value,
            PermissionCode.BANKING_RECONCILE.value,
            PermissionCode.EXPENSES_VIEW.value,
            PermissionCode.EXPENSES_WRITE.value,
            PermissionCode.CASHFLOW_VIEW.value,
            PermissionCode.TAX_VIEW.value,
            PermissionCode.TAX_MANAGE.value,
            PermissionCode.REPORTS_VIEW.value,
            PermissionCode.PAYROLL_VIEW.value,
            PermissionCode.EMPLOYEES_VIEW.value,
            PermissionCode.AI_CHAT_USE.value,
        ],
    },
    RoleCode.AR_EXECUTIVE: {
        "name": "Accounts Receivable Executive",
        "description": "Manages customer invoices, reminders, negotiations, and collections. Cannot initiate bank transfers.",
        "permissions": [
            PermissionCode.COMPANY_VIEW.value,
            PermissionCode.CUSTOMERS_VIEW.value,
            PermissionCode.CUSTOMERS_WRITE.value,
            PermissionCode.SALES_INVOICES_VIEW.value,
            PermissionCode.SALES_INVOICES_WRITE.value,
            PermissionCode.SALES_INVOICES_VALIDATE.value,
            PermissionCode.RECOVERY_VIEW.value,
            PermissionCode.RECOVERY_PREPARE.value,
            PermissionCode.DISPUTES_MANAGE.value,
            PermissionCode.AI_CHAT_USE.value,
        ],
    },
    RoleCode.AP_EXECUTIVE: {
        "name": "Accounts Payable Executive",
        "description": "Manages supplier bills, expenses, and prepares payment batches. Cannot authorize transfers.",
        "permissions": [
            PermissionCode.COMPANY_VIEW.value,
            PermissionCode.SUPPLIERS_VIEW.value,
            PermissionCode.SUPPLIERS_WRITE.value,
            PermissionCode.PURCHASE_INVOICES_VIEW.value,
            PermissionCode.PURCHASE_INVOICES_WRITE.value,
            PermissionCode.PAYMENTS_PREPARE.value,
            PermissionCode.EXPENSES_VIEW.value,
            PermissionCode.EXPENSES_WRITE.value,
            PermissionCode.AI_CHAT_USE.value,
        ],
    },
    RoleCode.ACCOUNTANT: {
        "name": "Accountant",
        "description": "Handles ledger verification, bank reconciliation, tax records, and financial reports.",
        "permissions": [
            PermissionCode.COMPANY_VIEW.value,
            PermissionCode.CUSTOMERS_VIEW.value,
            PermissionCode.SALES_INVOICES_VIEW.value,
            PermissionCode.SALES_INVOICES_VALIDATE.value,
            PermissionCode.SUPPLIERS_VIEW.value,
            PermissionCode.PURCHASE_INVOICES_VIEW.value,
            PermissionCode.FINANCE_DASHBOARD_VIEW.value,
            PermissionCode.BANKING_VIEW.value,
            PermissionCode.BANKING_RECONCILE.value,
            PermissionCode.EXPENSES_VIEW.value,
            PermissionCode.EXPENSES_WRITE.value,
            PermissionCode.CASHFLOW_VIEW.value,
            PermissionCode.TAX_VIEW.value,
            PermissionCode.TAX_MANAGE.value,
            PermissionCode.REPORTS_VIEW.value,
            PermissionCode.AUDIT_VIEW.value,
            PermissionCode.AI_CHAT_USE.value,
        ],
    },
    RoleCode.PAYROLL_ADMIN: {
        "name": "Payroll Administrator",
        "description": "Manages employee records, salary structures, and payroll runs.",
        "permissions": [
            PermissionCode.COMPANY_VIEW.value,
            PermissionCode.EMPLOYEES_VIEW.value,
            PermissionCode.EMPLOYEES_WRITE.value,
            PermissionCode.PAYROLL_VIEW.value,
            PermissionCode.PAYROLL_WRITE.value,
            PermissionCode.AI_CHAT_USE.value,
        ],
    },
    RoleCode.HR_LIMITED: {
        "name": "HR Administrator (Limited Payroll)",
        "description": "Restricted to employee onboarding and limited payroll view; blocked from company cash, AR/AP, and banking.",
        "permissions": [
            PermissionCode.COMPANY_VIEW.value,
            PermissionCode.EMPLOYEES_VIEW.value,
            PermissionCode.EMPLOYEES_WRITE.value,
            PermissionCode.PAYROLL_VIEW.value,
        ],
    },
    RoleCode.AUDITOR: {
        "name": "Read-only Auditor",
        "description": "Read-only access across verified financial records, reports, and audit logs.",
        "permissions": [
            PermissionCode.COMPANY_VIEW.value,
            PermissionCode.AUDIT_VIEW.value,
            PermissionCode.CUSTOMERS_VIEW.value,
            PermissionCode.SALES_INVOICES_VIEW.value,
            PermissionCode.RECOVERY_VIEW.value,
            PermissionCode.SUPPLIERS_VIEW.value,
            PermissionCode.PURCHASE_INVOICES_VIEW.value,
            PermissionCode.FINANCE_DASHBOARD_VIEW.value,
            PermissionCode.BANKING_VIEW.value,
            PermissionCode.EXPENSES_VIEW.value,
            PermissionCode.CASHFLOW_VIEW.value,
            PermissionCode.TAX_VIEW.value,
            PermissionCode.REPORTS_VIEW.value,
        ],
    },
}
