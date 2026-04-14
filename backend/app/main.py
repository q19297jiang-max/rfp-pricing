"""FastAPI application entry point."""
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .core.config import settings
from .core.database import init_db


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize DB structures and lightweight compatibility patches."""
    init_db()
    yield

# Create FastAPI app
app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description="RFP Pricing Platform - AI-powered pricing and quotation system",
    lifespan=lifespan,
)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/")
async def root():
    """Root endpoint."""
    return {
        "app": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "status": "running",
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy"}


# Import routers
from .api import auth, users, pricing_catalog, margin_rules, projects, quotations, dashboard, financial_metrics, documents, chat, resource_sizing, ai, vendor
from .api.bank import baselines, rfp, vendors, benchmarks

# Include routers
app.include_router(auth.router, prefix="/api/v1/auth", tags=["Authentication"])
app.include_router(users.router, prefix="/api/v1/users", tags=["Users"])
app.include_router(pricing_catalog.router, prefix="/api/v1/catalog", tags=["Pricing Catalog"])
app.include_router(margin_rules.router, prefix="/api/v1/margin-rules", tags=["Margin Rules"])
app.include_router(resource_sizing.router, prefix="/api/v1/resource-sizing", tags=["Resource Sizing"])
app.include_router(projects.router, prefix="/api/v1/projects", tags=["Projects"])
app.include_router(quotations.router, prefix="/api/v1/quotations", tags=["Quotations"])
app.include_router(dashboard.router, prefix="/api/v1/dashboard", tags=["Dashboard"])
app.include_router(financial_metrics.router, prefix="/api/v1/financial-metrics", tags=["Financial Metrics"])
app.include_router(documents.router, prefix="/api/v1", tags=["Documents"])
app.include_router(chat.router, prefix="/api/v1", tags=["Chat"])
app.include_router(ai.router, prefix="/api/v1/ai", tags=["AI Services"])
# Bank-side workflow APIs
app.include_router(baselines.router, prefix="/api/v1", tags=["Bank Baselines"])
app.include_router(rfp.router, prefix="/api/v1", tags=["Bank RFP"])
app.include_router(vendors.router, prefix="/api/v1", tags=["Bank Vendors"])
app.include_router(benchmarks.router, prefix="/api/v1", tags=["Bank Benchmarks"])
# Vendor-side portal APIs
app.include_router(vendor.router, prefix="/api/v1", tags=["Vendor Portal"])
