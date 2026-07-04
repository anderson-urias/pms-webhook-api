import os
import uuid
import importlib
import pkgutil
from datetime import datetime, timezone
from time import perf_counter

import uvicorn
from fastapi import FastAPI, Request

from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from services.limiter import limiter
from services.logger_config import clear_log_context, set_log_context, setup_logger

app = FastAPI(
    title="API de Ingestão de Eventos - Camada Bronze",
    version="1.0.0",
    description=(
        "API para receber webhooks de PMS hoteleiro, validar autenticação, aplicar "
        "idempotência e registrar os eventos brutos na camada Bronze."
    ),
    contact={
        "name": "Time Predicta",
    },
    openapi_tags=[
        {
            "name": "Bronze bruto",
            "description": "Rotas de recepção e validação dos eventos brutos recebidos pela API.",
        }
    ],
)
logger = setup_logger("pipeline.main")

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)


def include_route_modules() -> None:
    routes_package = importlib.import_module("routes")

    for module_info in pkgutil.iter_modules(routes_package.__path__):
        module = importlib.import_module(f"routes.{module_info.name}")
        router = getattr(module, "router", None)

        if router is not None:
            app.include_router(router)


include_route_modules()


@app.middleware("http")
async def observability_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = request_id
    set_log_context(request_id=request_id)

    started = perf_counter()
    logger.info(
        "http_request_started",
        extra={"status_code": 0},
    )

    try:
        response = await call_next(request)
    except Exception as exc:
        duration_ms = round((perf_counter() - started) * 1000, 2)
        logger.exception(
            "http_request_failed",
            extra={
                "status_code": 500,
                "duration_ms": duration_ms,
                "error_type": type(exc).__name__,
            },
        )
        clear_log_context()
        raise

    duration_ms = round((perf_counter() - started) * 1000, 2)
    response.headers["X-Request-ID"] = request_id
    logger.info(
        "http_request_finished",
        extra={"status_code": response.status_code, "duration_ms": duration_ms},
    )
    clear_log_context()
    return response


@app.get("/teste")
def healthcheck():
    return {"status": "ok", "timestamp_utc": datetime.now(timezone.utc).isoformat()}


if __name__ == "__main__":
    porta = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=porta, reload=True)