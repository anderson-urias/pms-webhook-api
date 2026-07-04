import json
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import Header, HTTPException

from services.env_config import Config
from services.logger_config import set_log_context, setup_logger

logger = setup_logger("pipeline.dependencies")


class IdempotencyStore:
    def __init__(self):
        self._lock = threading.Lock()
        self._store = {}

    def _cleanup_expired(self) -> None:
        now = time.time()
        expired_keys = [key for key, (_, expires_at) in self._store.items() if expires_at <= now]
        for key in expired_keys:
            self._store.pop(key, None)

    def check_existing(self, key: str) -> Optional[str]:
        with self._lock:
            self._cleanup_expired()
            record = self._store.get(key)
            if record:
                return record[0]
            return None

    def save(self, key: str, request_id: str) -> None:
        with self._lock:
            self._cleanup_expired()
            expires_at = time.time() + Config.IDEMPOTENCY_TTL_SECONDS
            self._store[key] = (request_id, expires_at)

idempotency_store = IdempotencyStore()


ARQUIVO_CLIENTES = Path("clientes.json")
CLIENTES_CACHE_REFRESH_SECONDS = Config.CLIENTES_CACHE_REFRESH_SECONDS

_clientes_cache_lock = threading.Lock()
_clientes_cache = {}
_clientes_cache_mtime = None
_clientes_cache_last_check = 0.0
_clientes_cache_last_valid = None

def carregar_clientes_do_disco() -> dict:
    """Le clientes cadastrados do arquivo local."""
    if not ARQUIVO_CLIENTES.exists():
        return {}
        
    with open(ARQUIVO_CLIENTES, "r", encoding="utf-8") as f:
        dados = json.load(f)

    if not isinstance(dados, dict):
        raise ValueError("Arquivo clientes.json deve conter um objeto JSON")

    return dados


def obter_clientes_cadastrados() -> dict:
    """Retorna clientes usando cache com recarga por mtime."""
    global _clientes_cache
    global _clientes_cache_mtime
    global _clientes_cache_last_check
    global _clientes_cache_last_valid

    agora = time.time()

    with _clientes_cache_lock:
        if (agora - _clientes_cache_last_check) < CLIENTES_CACHE_REFRESH_SECONDS:
            logger.debug("auth_clients_cache_hit")
            return _clientes_cache

        _clientes_cache_last_check = agora

        try:
            mtime_atual = ARQUIVO_CLIENTES.stat().st_mtime if ARQUIVO_CLIENTES.exists() else None

            if mtime_atual == _clientes_cache_mtime:
                logger.debug("auth_clients_cache_unchanged")
                return _clientes_cache

            dados = carregar_clientes_do_disco()
            _clientes_cache = dados
            _clientes_cache_mtime = mtime_atual
            _clientes_cache_last_valid = dados
            logger.info("auth_clients_cache_reloaded", extra={"status_code": 200})
            return _clientes_cache

        except (json.JSONDecodeError, ValueError, OSError) as exc:
            if _clientes_cache_last_valid is not None:
                logger.warning(
                    "auth_clients_cache_fallback_last_valid",
                    extra={"error_type": type(exc).__name__},
                )
                return _clientes_cache_last_valid
            raise


def verificar_api_key(x_api_key: str = Header(default=None, alias="X-API-Key")) -> str:
    """Valida a chave de API e retorna o hotel_id associado."""
    if not Config.AUTH_ENABLED:
        logger.info("auth_disabled")
        return "hotel_desconhecido_auth_off"

    if not x_api_key:
        logger.warning("auth_missing_api_key", extra={"status_code": 401})
        raise HTTPException(status_code=401, detail="Header X-API-Key ausente")

    try:
        clientes_cadastrados = obter_clientes_cadastrados()
    except Exception as exc:
        logger.error(
            "auth_clients_registry_unavailable",
            extra={"status_code": 503, "error_type": type(exc).__name__},
        )
        raise HTTPException(status_code=503, detail="Cadastro de clientes temporariamente indisponivel") from exc

    cliente = clientes_cadastrados.get(x_api_key)

    if not cliente:
        logger.warning("auth_invalid_api_key", extra={"status_code": 401})
        raise HTTPException(status_code=401, detail="Chave de API invalida ou nao cadastrada")
        
    if not cliente.get("ativo"):
        logger.warning("auth_blocked_hotel", extra={"status_code": 403})
        raise HTTPException(status_code=403, detail="Acesso bloqueado para este hotel")

    hotel_id = cliente["hotel_id"]
    set_log_context(hotel_id=hotel_id)
    logger.info("auth_success", extra={"status_code": 200})
    return hotel_id