from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.config import CORS_ORIGINS, UPLOAD_DIR
from app.database import Base, SessionLocal, engine
from app.routers import admin_router, auth_router, dashboard_router, rules_router, scans_router
from app.seed import seed_database


@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    yield


app = FastAPI(
    title="LegalMetro Checker API",
    description="AI-assisted packaged commodity compliance system for Legal Metrology (Packaged Commodities) Rules, 2011 — Dept. of Consumer Affairs, Govt. of India.",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.mount("/uploads", StaticFiles(directory=str(UPLOAD_DIR)), name="uploads")

app.include_router(auth_router.router)
app.include_router(scans_router.router)
app.include_router(dashboard_router.router)
app.include_router(rules_router.router)
app.include_router(admin_router.router)


@app.get("/api/health")
def health_check():
    return {"status": "ok", "service": "LegalMetro Checker API"}
