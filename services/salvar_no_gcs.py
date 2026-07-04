import json
from datetime import datetime, timezone
from google.cloud import storage

from services.env_config import Config
from services.logger_config import setup_logger

logger = setup_logger("pipeline.services.salvar_no_gcs")

_storage_client = None

def get_storage_client():
    global _storage_client
    if _storage_client is None:
        _storage_client = storage.Client(project=Config.PROJECT_ID)
    return _storage_client

def salvar_no_gcs(
    raw_body: bytes, 
    metadata: dict, 
    request_id: str,
    evento: str,
    hotel_id: str = "desconhecido"
) -> dict:
    """Persiste um evento na camada bronze no GCS."""
    if not Config.PROJECT_ID or not Config.GCS_BUCKET_NAME_BRONZE:
        raise ValueError("Variaveis GCP_PROJECT_ID ou GCS_BUCKET_NAME_BRONZE nao configuradas")

    client = get_storage_client()
    bucket = client.bucket(Config.GCS_BUCKET_NAME_BRONZE)

    hoje = datetime.now(timezone.utc)
    ano = hoje.strftime("%Y")
    mes = hoje.strftime("%m")
    dia = hoje.strftime("%d")

    base_path = Config.GCS_PATH_BRONZE_RAW.strip("/")
    caminho_blob = (
        f"{base_path}/"
        f"hotel_id={hotel_id}/"
        f"evento={evento}/"
        f"ano={ano}/"
        f"mes={mes}/"
        f"dia={dia}/"
        f"{request_id}.json"
    )

    try:
        payload_dict = json.loads(raw_body)
    except json.JSONDecodeError:
        payload_dict = {"raw_bytes": raw_body.decode("utf-8", errors="ignore")}

    registro_unificado = {
        "metadata": metadata,
        "payload": payload_dict
    }

    mensagem_json = json.dumps(registro_unificado, ensure_ascii=False)

    try:
        blob = bucket.blob(caminho_blob)
        blob.upload_from_string(mensagem_json, content_type="application/json")
    except Exception as exc:
        logger.exception(
            "event_save_to_gcs_failed",
            extra={"status_code": 500, "error_type": type(exc).__name__},
        )
        raise

    logger.info("event_saved_to_gcs", extra={"status_code": 200})

    return {
        "status": "saved_to_gcs",
        "bucket": Config.GCS_BUCKET_NAME_BRONZE,
        "path": caminho_blob
    }