import hashlib
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status

# IMPORT NOVO: O nosso limitador que criámos isolado em services/limiter.py
from services.limiter import limiter 

from dependencies import idempotency_store, verificar_api_key
from services.env_config import Config
from services.logger_config import set_request_id, setup_logger

# O Padrão Adapter centralizando o roteamento
from services.despachante_eventos import despachar_evento

logger = setup_logger("pipeline.routes.checkout")
router = APIRouter(prefix="/webhook", tags=["Bronze Raw"])

@router.post("/checkout")
@limiter.limit(Config.RATE_LIMIT) # A LER DA VARIÁVEL DE AMBIENTE (ex: "30/minute")
async def receive_checkout_raw(
    request: Request,
    hotel_id: str = Depends(verificar_api_key),
    idempotency_key: str = Header(default=None, alias="Idempotency-Key"),
    x_request_id: str = Header(default=None, alias="X-Request-ID"),
):
    raw_body = await request.body()

    # 1. Tratamento de Exceção: Payload vazio
    if not raw_body:
        raise HTTPException(status_code=400, detail="Body vazio")

    # 2. Tratamento de Exceção: Payload gigante
    if len(raw_body) > Config.MAX_PAYLOAD_SIZE:
        raise HTTPException(status_code=413, detail="Payload excede limite configurado")

    # 3. Tratamento de Exceção: Apenas garante JSON válido
    try:
        json.loads(raw_body) 
    except json.JSONDecodeError as exc:
        logger.error(f"[Hotel: {hotel_id}] Payload descartado. JSON malformado: {exc.msg}")
        raise HTTPException(status_code=400, detail=f"JSON invalido: {exc.msg}") from exc

    evento = "checkout" 

    request_id = x_request_id or str(uuid.uuid4())
    set_request_id(request_id)
    payload_hash = hashlib.sha256(raw_body).hexdigest()

    # Idempotência (Check)
    if Config.IDEMPOTENCY_ENABLED and idempotency_key:
        existing_request_id = idempotency_store.check_existing(idempotency_key)
        if existing_request_id:
            logger.info(f"[Hotel: {hotel_id}] Requisicao idempotente reaproveitada")
            return {
                "status": "accepted",
                "request_id": existing_request_id,
                "idempotent_replay": True,
            }

    # 4. Metadados para rastreabilidade
    metadata = {
        "request_id": request_id,
        "hotel_id": hotel_id,
        "evento": evento,
        "received_at_utc": datetime.now(timezone.utc).isoformat(),
        "content_type": request.headers.get("content-type", "application/json"),
        "source_ip": request.client.host if request.client else None,
        "user_agent": request.headers.get("user-agent"),
        "payload_size_bytes": len(raw_body),
        "payload_sha256": payload_hash,
        "idempotency_key": idempotency_key,
        "path": str(request.url.path),
        "method": request.method,
    }

    # 5. A MÁGICA DO ADAPTER: A rota não sabe mais se vai pro Disco, GCS ou Pub/Sub!
    try:
        paths = despachar_evento(raw_body, metadata, request_id, evento, hotel_id)
    except Exception as exc:
        logger.error(f"[Hotel: {hotel_id}] Erro no roteamento/enfileiramento: {exc}")
        raise HTTPException(status_code=500, detail="Erro ao processar e rotear o evento") from exc

    # Idempotência (Save)
    if Config.IDEMPOTENCY_ENABLED and idempotency_key:
        idempotency_store.save(idempotency_key, request_id)

    logger.info(f"[Hotel: {hotel_id}] Webhook recebido e despachado com sucesso!")
    
    return {
        "status": "accepted",
        "request_id": request_id,
        "idempotent_replay": False,
        "storage": paths,
    }