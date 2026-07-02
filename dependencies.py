import json
import threading
import time
from pathlib import Path
from typing import Optional

from fastapi import Header, HTTPException

from services.env_config import Config

# ==========================================
# 1. GERENCIAMENTO DE IDEMPOTÊNCIA
# ==========================================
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


# ==========================================
# 2. GERENCIAMENTO DE IDENTIDADE (MULTI-TENANT)
# ==========================================
ARQUIVO_CLIENTES = Path("clientes.json")

def carregar_clientes_do_disco() -> dict:
    """Lê o arquivo JSON e converte para dicionário Python."""
    if not ARQUIVO_CLIENTES.exists():
        return {} # Retorna vazio se o arquivo ainda não existir
        
    with open(ARQUIVO_CLIENTES, "r", encoding="utf-8") as f:
        return json.load(f)

def verificar_api_key(x_api_key: str = Header(default=None, alias="X-API-Key")) -> str:
    """
    Autentica por header quando AUTH_ENABLED=true.
    Retorna o hotel_id correspondente à chave enviada.
    """
    # 1. Se a autenticação estiver desligada (ex: testes locais rápidos), retorna um hotel genérico
    if not Config.AUTH_ENABLED:
        return "hotel_desconhecido_auth_off"

    if not x_api_key:
        raise HTTPException(status_code=401, detail="Header X-API-Key ausente")

    # SOLUÇÃO DO DESAFIO: 
    # Ao chamar a função AQUI DENTRO, o arquivo JSON é lido do disco a cada requisição.
    # Se você adicionar um hotel no arquivo e salvar, a próxima requisição já o reconhece na hora!
    # (Em produção no Cloud Run, substituiremos isso por uma chamada ao Firestore com Cache).
    clientes_cadastrados = carregar_clientes_do_disco()

    cliente = clientes_cadastrados.get(x_api_key)

    if not cliente:
        raise HTTPException(status_code=401, detail="Chave de API invalida ou nao cadastrada")
        
    if not cliente.get("ativo"):
        raise HTTPException(status_code=403, detail="Acesso bloqueado para este hotel")

    # Retorna a identidade verdadeira do hotel baseada no cadastro
    return cliente["hotel_id"]