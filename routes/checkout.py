import hashlib
import json
import uuid
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
# slowapi para Rate Limiting (Será instanciado no main.py e importado aqui)
# from core.limiter import limiter 

from dependencies import idempotency_store, verificar_api_key
from services.env_config import Config
from services.logger_config import set_request_id, setup_logger
from services.salvar_no_disco import salvar_no_disco
from services.salvar_no_gcs import salvar_no_gcs

logger = setup_logger("pipeline.routes.checkout")
router = APIRouter(prefix="/webhook", tags=["Bronze Raw"])

# A MÁGICA ACONTECE AQUI: 
# Removemos a dependência do decorator e passamos para os parâmetros da função.
@router.post("/checkout")
# @limiter.limit("50/minute") # Rate Limiting: 50 requests por minuto por IP/Chave
async def receive_checkout_raw(
    request: Request,
    hotel_id: str = Depends(verificar_api_key), # <--- IDENTIDADE REAL VINDO DO JSON DE CLIENTES!
    idempotency_key: str = Header(default=None, alias="Idempotency-Key"),
    x_request_id: str = Header(default=None, alias="X-Request-ID"),
):
    raw_body = await request.body()

    # 1. Tratamento de Exceção: Payload vazio
    if not raw_body:
        raise HTTPException(status_code=400, detail="Body vazio")

    # 2. Tratamento de Exceção: Payload gigante (Proteção de Memória)
    if len(raw_body) > Config.MAX_PAYLOAD_SIZE:
        raise HTTPException(status_code=413, detail="Payload excede limite configurado")

    # 3. Tratamento de Exceção: Apenas garante que não mandaram um XML ou texto puro
    try:
        json.loads(raw_body) 
        # Não precisamos mais extrair o hotel_id daqui! Confiaremos na API Key.
    except json.JSONDecodeError as exc:
        logger.error(f"[Hotel: {hotel_id}] Payload descartado. JSON malformado: {exc.msg}")
        raise HTTPException(status_code=400, detail=f"JSON invalido: {exc.msg}") from exc

    evento = "checkout" # Fixo para esta rota

    request_id = x_request_id or str(uuid.uuid4())
    set_request_id(request_id)

    payload_hash = hashlib.sha256(raw_body).hexdigest()

    if Config.IDEMPOTENCY_ENABLED and idempotency_key:
        existing_request_id = idempotency_store.check_existing(idempotency_key)
        if existing_request_id:
            logger.info(f"[Hotel: {hotel_id}] Requisicao idempotente reaproveitada")
            return {
                "status": "accepted",
                "request_id": existing_request_id,
                "idempotent_replay": True,
            }

    # 4. hotel_id em TUDO (incluído nos metadados para rastreabilidade)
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

    paths = None
    
    # 5. Isolamento de Ambiente (DEV vs PROD) com tratamento individualizado
    if Config.AMBIENTE == "PROD":
        try:
            paths = salvar_no_gcs(raw_body, metadata, request_id, evento, hotel_id)
        except Exception as exc:
            logger.error(f"[Hotel: {hotel_id}] Erro ao salvar no GCS: {exc}")
            raise HTTPException(status_code=500, detail="Erro de ingestao na nuvem") from exc
            
    elif Config.AMBIENTE == "DEV":
        try: 
            paths = salvar_no_disco(raw_body, metadata, request_id, evento, hotel_id)
        except Exception as exc:
            logger.error(f"[Hotel: {hotel_id}] Erro ao salvar no disco local: {exc}")
            raise HTTPException(status_code=500, detail="Erro de ingestao local") from exc

    if Config.IDEMPOTENCY_ENABLED and idempotency_key:
        idempotency_store.save(idempotency_key, request_id)

    # Log estruturado com o hotel_id identificando quem enviou
    logger.info(f"[Hotel: {hotel_id}] Webhook bruto salvo na camada bronze (Ambiente: {Config.AMBIENTE})")
    
    return {
        "status": "accepted",
        "request_id": request_id,
        "idempotent_replay": False,
        "storage": paths,
    }