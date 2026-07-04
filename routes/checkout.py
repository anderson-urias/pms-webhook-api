import hashlib
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request

from services.limiter import limiter

from dependencies import idempotency_store, verificar_api_key
from services.env_config import Config
from services.logger_config import set_log_context, set_request_id, setup_logger
from services.despachante_eventos import despachar_evento

logger = setup_logger("pipeline.routes.checkout")
router = APIRouter(prefix="/webhook", tags=["Bronze bruto"])


@router.post(
    "/checkout",
    summary="Receber evento de checkout",
    description=(
        "Recebe o payload bruto do webhook de checkout, valida a API key, aplica "
        "regras de tamanho e idempotência e envia o evento para a camada Bronze."
    ),
)
@limiter.limit(Config.RATE_LIMIT)
async def receive_checkout_raw(
    request: Request,
    hotel_id: str = Depends(verificar_api_key),
    idempotency_key: str = Header(default=None, alias="Idempotency-Key"),
    x_request_id: str = Header(default=None, alias="X-Request-ID"),
):
    evento = "checkout"
    request_id = x_request_id or getattr(request.state, "request_id", None) or str(uuid.uuid4())
    set_request_id(request_id)
    set_log_context(request_id=request_id, hotel_id=hotel_id, evento=evento)

    raw_body = await request.body()
    payload_size = len(raw_body)

    if not raw_body:
        logger.warning("checkout_empty_body", extra={"status_code": 400})
        raise HTTPException(status_code=400, detail="Body vazio")

    if payload_size > Config.MAX_PAYLOAD_SIZE:
        logger.warning(
            "checkout_payload_too_large",
            extra={"status_code": 413},
        )
        raise HTTPException(status_code=413, detail="Payload excede limite configurado")

    try:
        json.loads(raw_body)
    except json.JSONDecodeError as exc:
        logger.error(
            "checkout_invalid_json",
            extra={"status_code": 400, "error_type": type(exc).__name__},
        )
        raise HTTPException(status_code=400, detail=f"JSON invalido: {exc.msg}") from exc

    payload_hash = hashlib.sha256(raw_body).hexdigest()

    if Config.IDEMPOTENCY_ENABLED and idempotency_key:
        existing_request_id = idempotency_store.check_existing(idempotency_key)
        if existing_request_id:
            logger.info(
                "checkout_idempotent_replay",
                extra={"status_code": 202},
            )
            return {
                "status": "accepted",
                "request_id": existing_request_id,
                "idempotent_replay": True,
            }

    metadata = {
        "request_id": request_id,
        "hotel_id": hotel_id,
        "evento": evento,
        "received_at_utc": datetime.now(timezone.utc).isoformat(),
        "content_type": request.headers.get("content-type", "application/json"),
        "source_ip": request.client.host if request.client else None,
        "user_agent": request.headers.get("user-agent"),
        "payload_size_bytes": payload_size,
        "payload_sha256": payload_hash,
        "idempotency_key": idempotency_key,
        "path": str(request.url.path),
        "method": request.method,
    }
    logger.info(
        "checkout_validated",
        extra={"status_code": 200},
    )

    try:
        paths = despachar_evento(raw_body, metadata, request_id, evento, hotel_id)
    except Exception as exc:
        logger.exception(
            "checkout_dispatch_failed",
            extra={"status_code": 500, "error_type": type(exc).__name__},
        )
        raise HTTPException(status_code=500, detail="Erro ao processar e rotear o evento") from exc

    if Config.IDEMPOTENCY_ENABLED and idempotency_key:
        idempotency_store.save(idempotency_key, request_id)

    logger.info(
        "checkout_accepted",
        extra={"status_code": 202},
    )

    return {
        "status": "accepted",
        "request_id": request_id,
        "idempotent_replay": False,
        "storage": paths,
    }