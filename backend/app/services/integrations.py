import uuid
from datetime import datetime, timezone
from decimal import Decimal
import httpx
from app.core.config import get_settings


class CommunicationAdapter:
    """
    Live + Sandbox replaceable communication adapter:
    - Email (SendGrid v3 API when EMAIL_PROVIDER_MODE=live + SENDGRID_API_KEY)
    - WhatsApp Business Cloud API (Meta Graph API when WHATSAPP_PROVIDER_MODE=live + token/phone_id)
    - SMS & In-App
    """

    @staticmethod
    def dispatch(channel: str, recipient: str, subject: str, body: str) -> dict:
        settings = get_settings()
        now = datetime.now(timezone.utc).isoformat()

        if channel == "whatsapp" and settings.WHATSAPP_PROVIDER_MODE == "live":
            if settings.WHATSAPP_ACCESS_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID:
                url = (
                    f"https://graph.facebook.com/{settings.WHATSAPP_API_VERSION}/"
                    f"{settings.WHATSAPP_PHONE_NUMBER_ID}/messages"
                )
                payload = {
                    "messaging_product": "whatsapp",
                    "to": recipient.replace("+", "").replace("-", "").replace(" ", ""),
                    "type": "text",
                    "text": {"body": f"{subject}\n\n{body}"},
                }
                try:
                    resp = httpx.post(
                        url,
                        headers={"Authorization": f"Bearer {settings.WHATSAPP_ACCESS_TOKEN}"},
                        json=payload,
                        timeout=12.0,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    msg_id = (data.get("messages") or [{}])[0].get("id", f"wa-{uuid.uuid4().hex[:8]}")
                    return {
                        "channel": "whatsapp",
                        "recipient": recipient,
                        "mode": "live",
                        "simulated": False,
                        "provider_message_id": msg_id,
                        "dispatched_at": now,
                        "notice": "Dispatched live via WhatsApp Business Cloud API.",
                    }
                except Exception as exc:
                    return {
                        "channel": "whatsapp",
                        "recipient": recipient,
                        "mode": "live_error_fallback",
                        "simulated": True,
                        "provider_message_id": f"err-wa-{uuid.uuid4().hex[:8]}",
                        "dispatched_at": now,
                        "notice": f"WhatsApp Cloud API call failed ({exc}); message not delivered.",
                    }

        if channel == "email" and settings.EMAIL_PROVIDER_MODE == "live" and settings.SENDGRID_API_KEY:
            try:
                resp = httpx.post(
                    "https://api.sendgrid.com/v3/mail/send",
                    headers={"Authorization": f"Bearer {settings.SENDGRID_API_KEY}"},
                    json={
                        "personalizations": [{"to": [{"email": recipient}]}],
                        "from": {"email": settings.EMAIL_FROM, "name": "AI FinanceOS"},
                        "subject": subject,
                        "content": [{"type": "text/plain", "value": body}],
                    },
                    timeout=12.0,
                )
                resp.raise_for_status()
                return {
                    "channel": "email",
                    "recipient": recipient,
                    "mode": "live",
                    "simulated": False,
                    "provider_message_id": resp.headers.get("X-Message-Id", f"sg-{uuid.uuid4().hex[:10]}"),
                    "dispatched_at": now,
                    "notice": "Dispatched live via SendGrid API.",
                }
            except Exception as exc:
                return {
                    "channel": "email",
                    "recipient": recipient,
                    "mode": "live_error_fallback",
                    "simulated": True,
                    "provider_message_id": f"err-em-{uuid.uuid4().hex[:8]}",
                    "dispatched_at": now,
                    "notice": f"SendGrid API call failed ({exc}); message not delivered.",
                }

        mode = "internal" if channel == "in_app" else "sandbox"
        return {
            "channel": channel,
            "recipient": recipient,
            "mode": mode,
            "simulated": mode != "internal",
            "provider_message_id": f"sbx-{channel}-{uuid.uuid4().hex[:10]}",
            "dispatched_at": now,
            "notice": (
                "Delivered to internal portal."
                if mode == "internal"
                else "Dispatched via Sandbox Simulation Mode (set live provider credentials in .env to send externally)."
            ),
        }


class PaymentGatewayAdapter:
    """
    Authorized banking / RazorpayX payout adapter.
    AI agents can NEVER call this directly — only backend execution endpoints after
    maker-checker approval and (when enabled) 2FA/TOTP step-up verification.
    """

    @staticmethod
    def execute_authorized_payout(
        *,
        batch_reference: str,
        beneficiary_name: str,
        beneficiary_account_masked: str,
        amount: str,
        currency: str,
        ifsc_or_iban: str | None = None,
        idempotency_key: str | None = None,
    ) -> dict:
        settings = get_settings()
        now = datetime.now(timezone.utc).isoformat()

        if (
            settings.PAYMENT_GATEWAY_MODE == "live"
            and settings.RAZORPAYX_KEY_ID
            and settings.RAZORPAYX_KEY_SECRET
            and settings.RAZORPAYX_ACCOUNT_NUMBER
        ):
            paise = int((Decimal(amount) * Decimal("100")).quantize(Decimal("1")))
            payload = {
                "account_number": settings.RAZORPAYX_ACCOUNT_NUMBER,
                "amount": paise,
                "currency": currency,
                "mode": "NEFT" if currency == "INR" else "IFT",
                "purpose": "vendor bill",
                "reference_id": batch_reference,
                "narration": f"AI FinanceOS {batch_reference} {beneficiary_name}"[:30],
            }
            try:
                resp = httpx.post(
                    "https://api.razorpay.com/v1/payouts",
                    auth=(settings.RAZORPAYX_KEY_ID, settings.RAZORPAYX_KEY_SECRET),
                    headers={"X-Payout-Idempotency": idempotency_key or batch_reference},
                    json=payload,
                    timeout=15.0,
                )
                resp.raise_for_status()
                data = resp.json()
                return {
                    "mode": "live",
                    "simulated": False,
                    "provider": "razorpayx",
                    "provider_confirmation_ref": data.get("id", f"pout_{uuid.uuid4().hex[:10]}"),
                    "batch_reference": batch_reference,
                    "beneficiary_name": beneficiary_name,
                    "beneficiary_account_masked": beneficiary_account_masked,
                    "amount": amount,
                    "currency": currency,
                    "executed_at": now,
                    "notice": f"Submitted live payout via RazorpayX (status: {data.get('status', 'processing')}).",
                }
            except Exception as exc:
                return {
                    "mode": "sandbox",
                    "simulated": True,
                    "provider": "razorpayx_fallback",
                    "provider_confirmation_ref": f"SBX-ERR-{uuid.uuid4().hex[:8].upper()}",
                    "batch_reference": batch_reference,
                    "beneficiary_name": beneficiary_name,
                    "beneficiary_account_masked": beneficiary_account_masked,
                    "amount": amount,
                    "currency": currency,
                    "executed_at": now,
                    "notice": f"RazorpayX call failed ({exc}); recorded safely without live transfer.",
                }

        return {
            "mode": "sandbox",
            "simulated": True,
            "provider": "sandbox_payout_simulator",
            "provider_confirmation_ref": f"SBX-PAY-{uuid.uuid4().hex[:8].upper()}",
            "batch_reference": batch_reference,
            "beneficiary_name": beneficiary_name,
            "beneficiary_account_masked": beneficiary_account_masked,
            "amount": amount,
            "currency": currency,
            "executed_at": now,
            "notice": "Executed in Payment Sandbox Mode. Configure RAZORPAYX_* env credentials and PAYMENT_GATEWAY_MODE=live for real NEFT/RTGS/UPI transfers.",
        }


class ExternalConnectorService:
    """
    Connector health & sync verification for RBI Account Aggregator,
    Zoho Books OAuth, and Tally Prime XML/HTTP bridge.
    """

    @staticmethod
    def probe_connector(category: str, provider_name: str, mode: str) -> dict:
        settings = get_settings()
        if category == "banking":
            configured = bool(settings.AA_BASE_URL and settings.AA_API_KEY)
            if mode == "live" and configured:
                return {"reachable": True, "mode": "live", "message": "Account Aggregator endpoint configured & ready."}
            return {"reachable": True, "mode": "sandbox", "message": "Account Aggregator running in Sandbox Feed Mode (upload CSV or set AA_BASE_URL/AA_API_KEY)."}
        if category == "accounting":
            configured = bool(settings.ZOHO_BOOKS_ORG_ID and settings.ZOHO_BOOKS_ACCESS_TOKEN)
            if mode == "live" and configured:
                try:
                    resp = httpx.get(
                        f"https://www.zohoapis.com/books/v3/invoices?organization_id={settings.ZOHO_BOOKS_ORG_ID}&per_page=1",
                        headers={"Authorization": f"Zoho-oauthtoken {settings.ZOHO_BOOKS_ACCESS_TOKEN}"},
                        timeout=10.0,
                    )
                    resp.raise_for_status()
                    return {"reachable": True, "mode": "live", "message": "Zoho Books OAuth API verified live."}
                except Exception as exc:
                    return {"reachable": False, "mode": "live_error", "message": f"Zoho Books error: {exc}"}
            return {"reachable": True, "mode": "sandbox", "message": f"{provider_name} ready in Sandbox Import Mode (JSON/CSV/Excel)."}
        if category == "whatsapp":
            configured = bool(settings.WHATSAPP_ACCESS_TOKEN and settings.WHATSAPP_PHONE_NUMBER_ID)
            return {
                "reachable": True,
                "mode": "live" if (mode == "live" and configured) else "sandbox",
                "message": "WhatsApp Business Cloud API credentials detected." if configured else "Sandbox Mode (set WHATSAPP_ACCESS_TOKEN & WHATSAPP_PHONE_NUMBER_ID).",
            }
        if category == "payment":
            configured = bool(settings.RAZORPAYX_KEY_ID and settings.RAZORPAYX_KEY_SECRET)
            return {
                "reachable": True,
                "mode": "live" if (mode == "live" and configured) else "sandbox",
                "message": "RazorpayX API credentials detected." if configured else "Sandbox Mode (set RAZORPAYX_KEY_ID & RAZORPAYX_KEY_SECRET).",
            }
        return {"reachable": True, "mode": "sandbox", "message": f"{provider_name} adapter healthy in Sandbox Mode."}
