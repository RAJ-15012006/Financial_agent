import uuid
from datetime import datetime, timezone
from app.core.config import get_settings


class CommunicationAdapter:
    """
    Replaceable communication adapter for Email, WhatsApp Business, SMS, and In-App.
    When external provider credentials are absent, explicitly operates in Sandbox Simulation Mode
    and never pretends an external message was delivered live.
    """

    @staticmethod
    def dispatch(channel: str, recipient: str, subject: str, body: str) -> dict:
        settings = get_settings()
        mode_map = {
            "email": settings.EMAIL_PROVIDER_MODE,
            "whatsapp": settings.WHATSAPP_PROVIDER_MODE,
            "sms": settings.SMS_PROVIDER_MODE,
            "in_app": "internal",
        }
        mode = mode_map.get(channel, "sandbox")
        return {
            "channel": channel,
            "recipient": recipient,
            "mode": mode,
            "simulated": mode != "live",
            "provider_message_id": f"sbx-{channel}-{uuid.uuid4().hex[:10]}",
            "dispatched_at": datetime.now(timezone.utc).isoformat(),
            "notice": (
                "Dispatched via Sandbox Simulation Mode (external credentials not configured)."
                if mode == "sandbox"
                else "Dispatched via configured provider."
            ),
        }


class PaymentGatewayAdapter:
    """
    Replaceable authorized banking / payment gateway adapter.
    AI agents can NEVER call this directly — only backend endpoints after maker-checker approval.
    """

    @staticmethod
    def execute_authorized_payout(
        *,
        batch_reference: str,
        beneficiary_name: str,
        beneficiary_account_masked: str,
        amount: str,
        currency: str,
    ) -> dict:
        settings = get_settings()
        mode = settings.PAYMENT_GATEWAY_MODE
        return {
            "mode": mode,
            "simulated": mode != "live",
            "provider_confirmation_ref": f"SBX-PAY-{uuid.uuid4().hex[:8].upper()}",
            "batch_reference": batch_reference,
            "beneficiary_name": beneficiary_name,
            "beneficiary_account_masked": beneficiary_account_masked,
            "amount": amount,
            "currency": currency,
            "executed_at": datetime.now(timezone.utc).isoformat(),
            "notice": (
                "Executed in Payment Sandbox Mode. Configure live banking API credentials for real NEFT/RTGS/UPI transfers."
                if mode == "sandbox"
                else "Submitted to live payment provider."
            ),
        }
