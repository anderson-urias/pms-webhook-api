import json
import os
from datetime import datetime, timezone

from services.env_config import Config
from services.logger_config import setup_logger

logger = setup_logger("pipeline.services.salvar_no_disco")

def salvar_no_disco(
    raw_body: bytes, 
    metadata: dict, 
    request_id: str, 
    evento: str, 
    hotel_id: str = "desconhecido"
) -> dict:
    """Persiste um evento na camada bronze local."""
    hoje = datetime.now(timezone.utc)
    ano = hoje.strftime("%Y")
    mes = hoje.strftime("%m")
    dia = hoje.strftime("%d")

    pasta_base = Config.BASE_DIR / Config.GCS_PATH_BRONZE_RAW.strip("/")
    pasta_particionada = (
        pasta_base /  
        f"hotel_id={hotel_id}" / 
        f"evento={evento}" /
        f"ano={ano}" / 
        f"mes={mes}" / 
        f"dia={dia}"
    )

    os.makedirs(pasta_particionada, exist_ok=True)
    arquivo_path = pasta_particionada / f"{request_id}.json"

    try:
        payload_dict = json.loads(raw_body)
    except json.JSONDecodeError:
        payload_dict = {"raw_bytes": raw_body.decode("utf-8", errors="ignore")}

    registro_unificado = {
        "metadata": metadata,
        "payload": payload_dict
    }

    with open(arquivo_path, "w", encoding="utf-8") as f:
        json.dump(registro_unificado, f, ensure_ascii=False)

    logger.info("event_saved_to_disk", extra={"status_code": 200})

    return {
        "status": "saved_to_disk",
        "path": str(arquivo_path)
    }