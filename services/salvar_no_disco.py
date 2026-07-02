import json
import os
from services.logger_config import setup_logger
from datetime import datetime, timezone
from pathlib import Path
from services.env_config import Config

logger = setup_logger("pipeline.services.salvar_no_disco")

def salvar_no_disco(
    raw_body: bytes, 
    metadata: dict, 
    request_id: str, 
    evento: str, 
    hotel_id: str = "desconhecido"
) -> dict:
    """
    Salva payload bruto e metadados no disco local utilizando Particionamento Hive.
    O caminho gerado será otimizado para leitura de Data Lakes.
    """
    # 1. Definir a granularidade de tempo (UTC para evitar problemas de fuso)
    hoje = datetime.now(timezone.utc)
    ano = hoje.strftime("%Y")
    mes = hoje.strftime("%m")
    dia = hoje.strftime("%d")

    # 2. Construir o construtor de caminho (Path Builder)
    # Ex: /seu/diretorio/data/bronze/evento=checkout/hotel_id=123/ano=2026/mes=06/dia=29
    pasta_base = Config.BASE_DIR / Config.GCS_PATH_BRONZE_RAW.strip("/")
    
    pasta_particionada = (
        pasta_base / 
        f"evento={evento}" / 
        f"hotel_id={hotel_id}" / 
        f"ano={ano}" / 
        f"mes={mes}" / 
        f"dia={dia}"
    )

    # 3. Criar a estrutura de diretórios fisicamente no disco
    # exist_ok=True garante que não dê erro se a pasta de hoje já existir
    os.makedirs(pasta_particionada, exist_ok=True)

    # 4. Definir os caminhos finais dos arquivos
    payload_path = pasta_particionada / f"{request_id}.json"
    metadata_path = pasta_particionada / f"{request_id}.metadata.json"

    # 5. Escrever os arquivos no disco
    # O raw_body já vem em bytes do FastAPI, então usamos "wb" (write binary)
    with open(payload_path, "wb") as f_payload:
        f_payload.write(raw_body)

    # O metadata é um dict, então usamos json.dump
    with open(metadata_path, "w", encoding="utf-8") as f_meta:
        json.dump(metadata, f_meta, ensure_ascii=False, indent=2)

    logger.info(f"Salvo localmente com particionamento: {payload_path}")

    return {
        "payload_path": str(payload_path),
        "metadata_path": str(metadata_path),
    }