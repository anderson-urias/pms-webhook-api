import json
from datetime import datetime, timezone

from services.env_config import Config
from services.logger_config import setup_logger

logger = setup_logger("pipeline.services.salvar_no_gcs")

def salvar_no_gcs(
    raw_body: bytes, 
    metadata: dict, 
    request_id: str,
    evento: str,
    hotel_id: str = "desconhecido"
) -> dict:
    """Salva payload bruto e metadados no bucket bronze com Particionamento Hive."""
    from google.cloud import storage

    if not Config.BUCKET_NAME_BRONZE:
        raise ValueError("GCS_BUCKET_NAME_BRONZE nao configurado")

    client = storage.Client(project=Config.PROJECT_ID or None)
    bucket = client.bucket(Config.BUCKET_NAME_BRONZE)

    # 1. Definir a granularidade de tempo (UTC para evitar problemas de fuso)
    hoje = datetime.now(timezone.utc)
    ano = hoje.strftime("%Y")
    mes = hoje.strftime("%m")
    dia = hoje.strftime("%d")

    # 2. Path Builder com Particionamento Hive (GCS usa caminhos como strings diretas)
    prefix = Config.GCS_PATH_BRONZE_RAW.strip("/")
    pasta_particionada = f"{prefix}/evento={evento}/hotel_id={hotel_id}/ano={ano}/mes={mes}/dia={dia}"

    # 3. Definir os caminhos finais dos arquivos
    payload_path = f"{pasta_particionada}/{request_id}.json"
    metadata_path = f"{pasta_particionada}/{request_id}.metadata.json"

    # 4. Upload no GCP (direto da memória)
    payload_blob = bucket.blob(payload_path)
    payload_blob.upload_from_string(raw_body, content_type="application/json")

    metadata_blob = bucket.blob(metadata_path)
    metadata_blob.upload_from_string(
        json.dumps(metadata, ensure_ascii=False),
        content_type="application/json",
    )

    logger.info(f"Upload concluido com particionamento: gs://{Config.BUCKET_NAME_BRONZE}/{payload_path}")

    return {
        "payload_path": f"gs://{Config.BUCKET_NAME_BRONZE}/{payload_path}",
        "metadata_path": f"gs://{Config.BUCKET_NAME_BRONZE}/{metadata_path}",
    }