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
    """
    Salva o evento diretamente no Disco Local (Simulando a Camada Bronze).
    Cria um arquivo único (.json) por evento (Stateless / Landing Zone).
    """
    hoje = datetime.now(timezone.utc)
    ano = hoje.strftime("%Y")
    mes = hoje.strftime("%m")
    dia = hoje.strftime("%d")

    # 1. Construtor de caminho (Isolamento Físico: hotel_id > evento)
    pasta_base = Config.BASE_DIR / Config.GCS_PATH_BRONZE_RAW.strip("/")
    pasta_particionada = (
        pasta_base /  
        f"hotel_id={hotel_id}" / 
        f"evento={evento}" /
        f"ano={ano}" / 
        f"mes={mes}" / 
        f"dia={dia}"
    )

    # Cria as pastas se não existirem
    os.makedirs(pasta_particionada, exist_ok=True)

    # 2. Caminho do arquivo exato usando o Request ID
    arquivo_path = pasta_particionada / f"{request_id}.json"

    # 3. Faz o parse seguro do body
    try:
        payload_dict = json.loads(raw_body)
    except json.JSONDecodeError:
        payload_dict = {"raw_bytes": raw_body.decode("utf-8", errors="ignore")}

    # 4. Une os dados
    registro_unificado = {
        "metadata": metadata,
        "payload": payload_dict
    }
    
    # 5. Salva o arquivo único no disco
    with open(arquivo_path, "w", encoding="utf-8") as f:
        json.dump(registro_unificado, f, ensure_ascii=False)
            
    logger.debug(f"[Hotel: {hotel_id}] Evento salvo no Disco: {arquivo_path}")

    return {
        "status": "saved_to_disk",
        "path": str(arquivo_path)
    }