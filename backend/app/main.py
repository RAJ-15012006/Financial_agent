from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import inspect, text
from app.api import ai, auth, banking, companies, finance, invoices, parties, payments, recovery
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.seed import seed_demo_data

settings = get_settings()


def _ensure_incremental_columns() -> None:
    inspector = inspect(engine)
    if "users" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("users")}
        if "totp_secret" not in cols:
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE users ADD COLUMN totp_secret VARCHAR(64)"))
        with engine.begin() as conn:
            conn.execute(
                text("UPDATE users SET full_name = 'Raj' WHERE email = 'owner@bharatprecision.in' AND full_name = 'Rajesh Sharma (Owner)'")
            )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    Base.metadata.create_all(bind=engine)
    _ensure_incremental_columns()
    db = SessionLocal()
    try:
        seed_demo_data(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="Unified AI MSME Money Recovery & Financial Operations Platform",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS + ["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(companies.router)
app.include_router(parties.router)
app.include_router(invoices.router)
app.include_router(recovery.router)
app.include_router(finance.router)
app.include_router(banking.router)
app.include_router(payments.router)
app.include_router(ai.router)


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "modes": {
            "ai": "openai" if settings.OPENAI_API_KEY else "grounded_deterministic",
            "email": settings.EMAIL_PROVIDER_MODE,
            "whatsapp": settings.WHATSAPP_PROVIDER_MODE,
            "banking": settings.BANKING_PROVIDER_MODE,
            "payment_gateway": settings.PAYMENT_GATEWAY_MODE,
        },
    }
