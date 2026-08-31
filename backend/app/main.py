import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import assistant, auth, canonical_tax_data, dashboard, documents, itr_filing, itr_schema_mapping, preparation, reconciliation, tax_calculations, tax_profile
from app.core.config import get_settings
from app.core.exceptions import install_exception_handlers
from app.core.logging import configure_logging

settings = get_settings()
configure_logging()
app = FastAPI(title=settings.app_name, version="1.0.0", description="Educational ITR preparation assistance for salaried employees in India.")
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_url], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
install_exception_handlers(app)


@app.middleware("http")
async def request_id(request: Request, call_next):
    request_id_value = request.headers.get("X-Request-ID", str(uuid.uuid4()))
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id_value
    return response


@app.get("/health", tags=["System"])
def health(): return {"status": "ok"}


for router in (auth.router, tax_profile.router, documents.router, dashboard.router, reconciliation.router, tax_calculations.router, canonical_tax_data.router, preparation.router, itr_filing.router, itr_schema_mapping.router, assistant.router):
    app.include_router(router, prefix=settings.api_prefix)
