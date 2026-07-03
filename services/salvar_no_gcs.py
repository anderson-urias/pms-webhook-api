import json
from datetime import datetime, timezone
from google.cloud import storage

from services.env_config import Config
from services.logger_config import setup_logger

logger = setup_logger("pipeline.services.salvar_no_gcs")

# BOAS PRÁTICAS: Instanciamos o cliente FORA da função.
# Isso reaproveita a conexão de rede entre requisições no Cloud Run, deixando a API muito mais rápida.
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
    """
    Salva o evento diretamente no Google Cloud Storage (Camada Bronze - Zona de Pouso).
    Cria um arquivo único por evento para evitar perdas de memória (Stateless).
    """
    # Validação de segurança
    if not Config.PROJECT_ID or not Config.GCS_BUCKET_NAME_BRONZE:
        raise ValueError("Variaveis GCP_PROJECT_ID ou GCS_BUCKET_NAME_BRONZE nao configuradas")

    client = get_storage_client()
    bucket = client.bucket(Config.GCS_BUCKET_NAME_BRONZE)

    # 1. Datas para o particionamento
    hoje = datetime.now(timezone.utc)
    ano = hoje.strftime("%Y")
    mes = hoje.strftime("%m")
    dia = hoje.strftime("%d")

    # 2. Constrói o caminho exato do arquivo (Isolamento Físico: hotel_id > evento)
    # Ex: data/bronze/hotel_id=123/evento=checkout/ano=2026/mes=07/dia=02/uuid-123.json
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

    # 3. Tenta fazer o parse seguro do body
    try:
        payload_dict = json.loads(raw_body)
    except json.JSONDecodeError:
        payload_dict = {"raw_bytes": raw_body.decode("utf-8", errors="ignore")}

    # 4. Une os dados
    registro_unificado = {
        "metadata": metadata,
        "payload": payload_dict
    }

    # 5. Converte para string JSON
    mensagem_json = json.dumps(registro_unificado, ensure_ascii=False)

    # 6. Faz o Upload síncrono para o GCS
    blob = bucket.blob(caminho_blob)
    
    # Define o content-type para o GCS saber que é um JSON
    blob.upload_from_string(mensagem_json, content_type="application/json")

    logger.info(f"[Hotel: {hotel_id}] Evento salvo no GCS: {caminho_blob}")

    return {
        "status": "saved_to_gcs",
        "bucket": Config.GCS_BUCKET_NAME_BRONZE,
        "path": caminho_blob
    }