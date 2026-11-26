import json
import logging
import re
from time import monotonic

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError, SQLAlchemyError

from app.api import admin, auth, checkout, commerce, operations, projects
from app.core.config import get_settings
from app.core.database import transaction, uid

settings = get_settings()
logging.basicConfig(level=settings.log_level, format="%(asctime)s %(levelname)s %(name)s %(message)s")
logger = logging.getLogger("signalbase.api")
app = FastAPI(title=settings.app_name, version="0.1.0", description="AI visibility and GEO project API")
app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=True,
                   allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
                   allow_headers=["Content-Type", "X-CSRF-Token"], expose_headers=["X-Request-ID", "Retry-After"])


@app.middleware("http")
async def request_context(request: Request, call_next):
    ident, started = uid(), monotonic()
    origin = request.headers.get("origin")
    length = request.headers.get("content-length", "0")
    mutation = request.method not in {"GET", "HEAD", "OPTIONS"}
    gateway_callback = re.fullmatch(r"/api/v1/billing/gateway/(return|notify)/[a-f0-9]{64}", request.url.path)
    trusted_callback = gateway_callback and origin and origin.rstrip("/") == settings.payment_gateway_origin.strip().rstrip("/")
    if origin and mutation and origin.rstrip("/") not in settings.origins and not trusted_callback:
        response = JSONResponse({"detail": "This request origin is not permitted."}, 403)
    elif mutation and (not length.isdigit() or int(length) > 1_000_000):
        response = JSONResponse({"detail": "Request body is too large."}, 413)
    elif mutation and request.headers.get("transfer-encoding"):
        response = JSONResponse({"detail": "Send a JSON body with a bounded content length."}, 411)
    else:
        response = await call_next(request)
    response.headers["X-Request-ID"] = ident
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers.setdefault("Cache-Control", "no-store")
    route = request.scope.get("route")
    logger.info(json.dumps({"request_id": ident, "method": request.method, "route": getattr(route, "path", "unmatched"),
                            "status": response.status_code, "duration_ms": round((monotonic() - started) * 1000)}))
    return response


@app.exception_handler(RequestValidationError)
async def invalid_input(request, error):
    return JSONResponse({"detail": "Check the submitted fields.",
                         "errors": [{"field": ".".join(map(str, item["loc"][1:])), "message": item["msg"]}
                                    for item in error.errors()]}, status_code=422)


@app.exception_handler(IntegrityError)
async def conflict(request, error):
    return JSONResponse({"detail": "This update conflicts with an existing record."}, status_code=409)


@app.get("/api/v1/health", tags=["Health"])
def health():
    try:
        with transaction() as db:
            db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise HTTPException(503, "The database is unavailable.") from None
    return {"status": "ready", "service": "signalbase-api"}


for router in (auth.router, projects.router, operations.router, commerce.router, checkout.router, admin.router):
    app.include_router(router, prefix="/api/v1")
