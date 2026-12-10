import base64
import csv
import hashlib
import io
import json
import re
from datetime import date, datetime, timedelta
from decimal import Decimal
import httpx
import openpyxl
from pypdf import PdfReader
from app.core.config import get_settings


def compute_file_hash(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def _parse_date(raw: str | None, fallback: date) -> str:
    if not raw:
        return fallback.isoformat()
    raw = str(raw).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%Y/%m/%d", "%d %b %Y", "%d %B %Y"):
        try:
            return datetime.strptime(raw, fmt).date().isoformat()
        except ValueError:
            continue
    return fallback.isoformat()


def _parse_amount(raw: str | None) -> str:
    if not raw:
        return "0.00"
    cleaned = re.sub(r"[^\d.]", "", str(raw))
    try:
        return f"{Decimal(cleaned):.2f}"
    except Exception:
        return "0.00"


def _extract_image_with_openai_vision(content: bytes, filename: str) -> dict | None:
    """
    Uses OpenAI Vision (when OPENAI_API_KEY is configured) to extract structured
    invoice fields from photo-captured or handwritten bills.
    """
    settings = get_settings()
    if not settings.OPENAI_API_KEY:
        return None
    lower = filename.lower()
    mime = "image/png" if lower.endswith(".png") else "image/jpeg"
    b64 = base64.b64encode(content).decode("ascii")
    try:
        from openai import OpenAI

        client = OpenAI(api_key=settings.OPENAI_API_KEY)
        resp = client.chat.completions.create(
            model=settings.OPENAI_VISION_MODEL,
            temperature=0.0,
            response_format={"type": "json_object"},
            messages=[
                {
                    "role": "system",
                    "content": (
                        "Extract invoice fields from this photo or handwritten bill into strict JSON with keys: "
                        "invoice_number, invoice_type ('sales' or 'purchase'), party_name, issue_date (YYYY-MM-DD), "
                        "due_date (YYYY-MM-DD), subtotal_amount, tax_amount, total_amount, payment_terms, "
                        "late_fee_clause_text, confidence (0..1)."
                    ),
                },
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": f"Extract invoice fields from {filename}."},
                        {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                    ],
                },
            ],
        )
        parsed = json.loads(resp.choices[0].message.content or "{}")
        today = date.today()
        total = Decimal(_parse_amount(str(parsed.get("total_amount", "0"))))
        tax = Decimal(_parse_amount(str(parsed.get("tax_amount", "0"))))
        subtotal = Decimal(_parse_amount(str(parsed.get("subtotal_amount") or max(Decimal("0.00"), total - tax))))
        return {
            "invoice_number": parsed.get("invoice_number") or f"VIS-{abs(hash(filename)) % 9000 + 1000}",
            "invoice_type": parsed.get("invoice_type", "sales") if parsed.get("invoice_type") in ("sales", "purchase") else "sales",
            "party_name": parsed.get("party_name") or "Vision Extracted Party",
            "issue_date": _parse_date(parsed.get("issue_date"), today),
            "due_date": _parse_date(parsed.get("due_date"), today + timedelta(days=30)),
            "subtotal_amount": f"{subtotal:.2f}",
            "tax_amount": f"{tax:.2f}",
            "total_amount": f"{total:.2f}",
            "payment_terms": parsed.get("payment_terms") or "Net 30",
            "late_fee_clause_text": parsed.get("late_fee_clause_text"),
            "confidence": float(parsed.get("confidence", 0.90)),
            "ocr_engine": "openai_vision_ocr",
            "raw_preview": f"Extracted via {settings.OPENAI_VISION_MODEL} Vision OCR",
        }
    except Exception:
        return None


def _extract_with_google_docai(content: bytes, filename: str) -> dict | None:
    """Optional Google Cloud Document AI Invoice Parser hook when configured."""
    settings = get_settings()
    if not settings.GOOGLE_DOCAI_ENDPOINT or not settings.GOOGLE_DOCAI_ACCESS_TOKEN:
        return None
    mime = "application/pdf" if filename.lower().endswith(".pdf") else "image/jpeg"
    try:
        resp = httpx.post(
            settings.GOOGLE_DOCAI_ENDPOINT,
            headers={"Authorization": f"Bearer {settings.GOOGLE_DOCAI_ACCESS_TOKEN}"},
            json={"rawDocument": {"content": base64.b64encode(content).decode("ascii"), "mimeType": mime}},
            timeout=20.0,
        )
        resp.raise_for_status()
        doc = resp.json().get("document", {})
        text = doc.get("text", "")
        if text:
            res = extract_invoice_from_text(text, filename)
            res["ocr_engine"] = "google_document_ai"
            return res
    except Exception:
        return None
    return None


def extract_invoice_from_text(text: str, filename: str) -> dict:
    inv_match = re.search(r"(?:Invoice\s*(?:No|Number|#)?[:\s]+)([A-Z0-9\-/]+)", text, re.IGNORECASE)
    party_match = re.search(r"(?:Bill\s*To|Customer|Vendor|Supplier|Party)[:\s]+([^\n\r]+)", text, re.IGNORECASE)
    amt_match = re.search(r"(?:Total\s*Amount|Grand\s*Total|Amount\s*Due|Total)[:\s₹$€]*([0-9,]+\.?\d*)", text, re.IGNORECASE)
    tax_match = re.search(r"(?:GST|VAT|Tax)[:\s₹$€]*([0-9,]+\.?\d*)", text, re.IGNORECASE)
    date_match = re.search(r"(?:Invoice\s*Date|Date)[:\s]+(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4})", text, re.IGNORECASE)
    due_match = re.search(r"(?:Due\s*Date)[:\s]+(\d{4}-\d{2}-\d{2}|\d{2}[/-]\d{2}[/-]\d{4})", text, re.IGNORECASE)
    terms_match = re.search(r"(?:Payment\s*Terms|Terms)[:\s]+([^\n\r]+)", text, re.IGNORECASE)
    late_match = re.search(r"(?:Late\s*(?:Fee|Payment|Interest)[^\n\r]*)", text, re.IGNORECASE)

    today = date.today()
    issue_str = _parse_date(date_match.group(1) if date_match else None, today)
    due_str = _parse_date(
        due_match.group(1) if due_match else None,
        date.fromisoformat(issue_str) + timedelta(days=30),
    )

    total = Decimal(_parse_amount(amt_match.group(1) if amt_match else "0"))
    tax = Decimal(_parse_amount(tax_match.group(1) if tax_match else "0"))
    subtotal = max(Decimal("0.00"), total - tax)

    inv_type = "purchase" if re.search(r"\b(purchase|vendor|supplier bill)\b", text, re.IGNORECASE) else "sales"
    confidence = Decimal("0.92") if (inv_match and amt_match and party_match) else Decimal("0.74")

    return {
        "invoice_number": inv_match.group(1).strip() if inv_match else f"EXT-{abs(hash(filename)) % 9000 + 1000}",
        "invoice_type": inv_type,
        "party_name": party_match.group(1).strip() if party_match else "Extracted Counterparty (Review Required)",
        "issue_date": issue_str,
        "due_date": due_str,
        "subtotal_amount": f"{subtotal:.2f}",
        "tax_amount": f"{tax:.2f}",
        "total_amount": f"{total:.2f}",
        "payment_terms": terms_match.group(1).strip() if terms_match else "Net 30",
        "late_fee_clause_text": late_match.group(0).strip() if late_match else None,
        "confidence": float(confidence),
        "ocr_engine": "pdf_text_extractor" if filename.lower().endswith(".pdf") else "structured_text_ocr",
        "raw_preview": text[:600],
    }


def extract_invoice_from_file(content: bytes, filename: str) -> dict:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        try:
            reader = PdfReader(io.BytesIO(content))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            if text.strip():
                return extract_invoice_from_text(text, filename)
        except Exception:
            pass
        docai = _extract_with_google_docai(content, filename)
        if docai:
            return docai
        return extract_invoice_from_text("", filename)

    if lower.endswith(".csv"):
        decoded = content.decode("utf-8", errors="ignore")
        reader = csv.DictReader(io.StringIO(decoded))
        rows = list(reader)
        if rows:
            first = {k.strip().lower(): (v or "").strip() for k, v in rows[0].items() if k}
            today = date.today()
            total = Decimal(_parse_amount(first.get("total_amount") or first.get("amount") or first.get("total")))
            tax = Decimal(_parse_amount(first.get("tax_amount") or first.get("gst") or "0"))
            subtotal = max(Decimal("0.00"), total - tax)
            return {
                "invoice_number": first.get("invoice_number") or first.get("invoice_no") or f"CSV-{today.strftime('%m%d')}",
                "invoice_type": first.get("invoice_type", "sales").lower(),
                "party_name": first.get("customer_name") or first.get("supplier_name") or first.get("party_name") or "CSV Party",
                "issue_date": _parse_date(first.get("issue_date"), today),
                "due_date": _parse_date(first.get("due_date"), today + timedelta(days=30)),
                "subtotal_amount": f"{subtotal:.2f}",
                "tax_amount": f"{tax:.2f}",
                "total_amount": f"{total:.2f}",
                "payment_terms": first.get("payment_terms") or "Net 30",
                "late_fee_clause_text": first.get("late_fee_clause"),
                "confidence": 0.96,
                "ocr_engine": "csv_structured_parser",
                "raw_preview": decoded[:400],
            }

    if lower.endswith(".xlsx") or lower.endswith(".xls"):
        try:
            wb = openpyxl.load_workbook(io.BytesIO(content), data_only=True)
            ws = wb.active
            rows = list(ws.iter_rows(values_only=True))
            if len(rows) >= 2:
                headers = [str(h or "").strip().lower() for h in rows[0]]
                vals = [str(v or "").strip() for v in rows[1]]
                row_map = dict(zip(headers, vals))
                today = date.today()
                total = Decimal(_parse_amount(row_map.get("total_amount") or row_map.get("amount") or "0"))
                tax = Decimal(_parse_amount(row_map.get("tax_amount") or row_map.get("gst") or "0"))
                subtotal = max(Decimal("0.00"), total - tax)
                return {
                    "invoice_number": row_map.get("invoice_number") or f"XLS-{today.strftime('%m%d')}",
                    "invoice_type": row_map.get("invoice_type", "sales").lower(),
                    "party_name": row_map.get("customer_name") or row_map.get("party_name") or "Excel Party",
                    "issue_date": _parse_date(row_map.get("issue_date"), today),
                    "due_date": _parse_date(row_map.get("due_date"), today + timedelta(days=30)),
                    "subtotal_amount": f"{subtotal:.2f}",
                    "tax_amount": f"{tax:.2f}",
                    "total_amount": f"{total:.2f}",
                    "payment_terms": row_map.get("payment_terms") or "Net 30",
                    "late_fee_clause_text": row_map.get("late_fee_clause"),
                    "confidence": 0.95,
                    "ocr_engine": "excel_structured_parser",
                    "raw_preview": json.dumps(row_map)[:400],
                }
        except Exception:
            pass

    if lower.endswith(".json"):
        try:
            payload = json.loads(content.decode("utf-8"))
            today = date.today()
            total = Decimal(_parse_amount(str(payload.get("total_amount", "0"))))
            tax = Decimal(_parse_amount(str(payload.get("tax_amount", "0"))))
            subtotal = max(Decimal("0.00"), total - tax)
            return {
                "invoice_number": payload.get("invoice_number") or f"JSON-{today.strftime('%m%d')}",
                "invoice_type": payload.get("invoice_type", "sales"),
                "party_name": payload.get("party_name") or payload.get("customer_name") or "Imported Party",
                "issue_date": _parse_date(payload.get("issue_date"), today),
                "due_date": _parse_date(payload.get("due_date"), today + timedelta(days=30)),
                "subtotal_amount": f"{subtotal:.2f}",
                "tax_amount": f"{tax:.2f}",
                "total_amount": f"{total:.2f}",
                "payment_terms": payload.get("payment_terms") or "Net 30",
                "late_fee_clause_text": payload.get("late_fee_clause_text"),
                "confidence": 0.99,
                "ocr_engine": "accounting_json_importer",
                "raw_preview": json.dumps(payload)[:400],
            }
        except Exception:
            pass

    # Photo-captured / handwritten bills (.png, .jpg, .jpeg, .webp)
    if lower.endswith((".png", ".jpg", ".jpeg", ".webp")):
        vision_res = _extract_image_with_openai_vision(content, filename)
        if vision_res:
            return vision_res
        docai_res = _extract_with_google_docai(content, filename)
        if docai_res:
            return docai_res
        today = date.today()
        return {
            "invoice_number": f"IMG-{abs(hash(filename)) % 9000 + 1000}",
            "invoice_type": "sales",
            "party_name": "Photo/Handwritten Bill (Set OPENAI_API_KEY or GOOGLE_DOCAI_* for Vision OCR)",
            "issue_date": today.isoformat(),
            "due_date": (today + timedelta(days=30)).isoformat(),
            "subtotal_amount": "0.00",
            "tax_amount": "0.00",
            "total_amount": "0.00",
            "payment_terms": "Net 30",
            "late_fee_clause_text": None,
            "confidence": 0.60,
            "ocr_engine": "image_ocr_sandbox_fallback",
            "raw_preview": f"Image {filename} queued for human validation (Vision OCR credentials not set).",
        }

    text = content.decode("utf-8", errors="ignore")
    if len(text.strip()) > 20 and lower.endswith((".txt", ".md")):
        return extract_invoice_from_text(text, filename)

    today = date.today()
    return {
        "invoice_number": f"DOC-{abs(hash(filename)) % 9000 + 1000}",
        "invoice_type": "sales",
        "party_name": "Uploaded Document Party (Verify OCR)",
        "issue_date": today.isoformat(),
        "due_date": (today + timedelta(days=30)).isoformat(),
        "subtotal_amount": "0.00",
        "tax_amount": "0.00",
        "total_amount": "0.00",
        "payment_terms": "Net 30",
        "late_fee_clause_text": None,
        "confidence": 0.65,
        "ocr_engine": "image_ocr_sandbox_fallback",
        "raw_preview": f"Document {filename} queued for human validation.",
    }
