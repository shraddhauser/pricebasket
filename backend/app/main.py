"""FastAPI application factory: settings, CORS, routers, and startup tasks (tables + price scheduler)."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.database import create_tables
from app.errors import register_error_handlers
from app.routers import admin, auth, cart_orders, compare, products, vendor
from app.scraping.scheduler import start_scheduler, stop_scheduler


@asynccontextmanager
async def lifespan(app: FastAPI):
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    create_tables()
    if get_settings().enable_scheduler:
        start_scheduler()
    yield
    stop_scheduler()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="PriceBasket API",
        description="Quick-commerce price comparison + multi-vendor marketplace",
        version="1.0.0",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_error_handlers(app)
    for module in (auth, products, cart_orders, vendor, admin, compare):
        app.include_router(module.router)

    @app.get("/api/health", tags=["health"])
    def health():
        """Uptime check used by Render and by the frontend status badge."""
        return {"status": "ok"}

    return app


app = create_app()
