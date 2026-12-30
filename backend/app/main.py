from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import JSONResponse

from app.api import account, admin, assessments, auth, compliance, domains, monitoring, organisations
from app.api.deps import COOKIE
from app.core.config import get_settings

s = get_settings()
docs = None if s.is_production else "/api/docs"
app = FastAPI(title="Sentriq API", version="0.1.0", docs_url=docs, redoc_url=None,
              openapi_url=None if s.is_production else "/api/openapi.json")


@app.middleware("http")
async def guard(request: Request, call_next):
    # Blocks cross-site form posts that would ride on the visitor's login cookie.
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        if (origin and origin != s.web_origin) or (not origin and COOKIE in request.cookies):
            return JSONResponse({"detail": "Request origin not allowed"}, 403)
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


v1 = APIRouter(prefix="/api/v1")
for module in (auth, account, organisations, domains, assessments, monitoring, compliance, admin):
    v1.include_router(module.router)
app.include_router(v1)


@app.get("/api/health")
def health():
    return {"ok": True}
