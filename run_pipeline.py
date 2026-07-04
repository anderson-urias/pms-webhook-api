import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from collections import defaultdict

from google.cloud import storage

from services.env_config import Config
from services.logger_config import setup_logger

logger = setup_logger("pipeline.jobs.agrupamento")

def agrupar_arquivos_locais():
    """Agrupa arquivos locais .json em lotes .jsonl por particao."""
    logger.info("local_batch_started", extra={"status_code": 200})
    pasta_base = Config.BASE_DIR / Config.GCS_PATH_BRONZE_RAW.strip("/")
    
    if not pasta_base.exists():
        logger.warning("local_batch_base_path_missing")
        return

    arquivos_json = list(pasta_base.rglob("*.json"))
    if not arquivos_json:
        logger.info("local_batch_no_pending_files", extra={"status_code": 200})
        return

    particoes = defaultdict(list)
    for arquivo in arquivos_json:
        particoes[arquivo.parent].append(arquivo)

    total_agrupados = 0
    for pasta, arquivos in particoes.items():
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        id_lote = str(uuid.uuid4())[:8]
        nome_arquivo_lote = pasta / f"consolidado_{timestamp}_{id_lote}.jsonl"

        try:
            with open(nome_arquivo_lote, 'w', encoding='utf-8') as arquivo_saida:
                for arquivo_pequeno in arquivos:
                    with open(arquivo_pequeno, 'r', encoding='utf-8') as f_in:
                        linha = json.dumps(json.load(f_in), ensure_ascii=False) + "\n"
                        arquivo_saida.write(linha)

            for arquivo_pequeno in arquivos:
                arquivo_pequeno.unlink()
                
            total_agrupados += len(arquivos)
            logger.info("local_partition_batched", extra={"status_code": 200})
        except Exception as exc:
            logger.exception(
                "local_partition_batch_failed",
                extra={"status_code": 500, "error_type": type(exc).__name__},
            )

    logger.info(
        f"local_batch_finished total_grouped_files={total_agrupados}",
        extra={"status_code": 200},
    )


def agrupar_arquivos_gcs():
    """Agrupa arquivos .json em GCS em lotes .jsonl por particao."""
    logger.info("gcs_batch_started", extra={"status_code": 200})
    client = storage.Client(project=Config.PROJECT_ID)
    bucket = client.bucket(Config.GCS_BUCKET_NAME_BRONZE)

    blobs = list(bucket.list_blobs(prefix=Config.GCS_PATH_BRONZE_RAW))
    blobs_json = [b for b in blobs if b.name.endswith('.json')]
    
    if not blobs_json:
        logger.info("gcs_batch_no_pending_files", extra={"status_code": 200})
        return

    particoes = defaultdict(list)
    for blob in blobs_json:
        prefixo_pasta = blob.name.rsplit('/', 1)[0] + '/'
        particoes[prefixo_pasta].append(blob)

    total_agrupados = 0
    for prefixo_pasta, blobs_da_pasta in particoes.items():
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        id_lote = str(uuid.uuid4())[:8]
        nome_lote_gcs = f"{prefixo_pasta}consolidado_{timestamp}_{id_lote}.jsonl"
        
        lote_em_memoria = ""
        
        try:
            for blob in blobs_da_pasta:
                conteudo = blob.download_as_string().decode('utf-8')
                lote_em_memoria += json.dumps(json.loads(conteudo), ensure_ascii=False) + "\n"

            blob_lote = bucket.blob(nome_lote_gcs)
            blob_lote.upload_from_string(lote_em_memoria, content_type="application/jsonl")

            for blob in blobs_da_pasta:
                blob.delete()
                
            total_agrupados += len(blobs_da_pasta)
            logger.info("gcs_partition_batched", extra={"status_code": 200})

        except Exception as exc:
            logger.exception(
                "gcs_partition_batch_failed",
                extra={"status_code": 500, "error_type": type(exc).__name__},
            )

    logger.info(
        f"gcs_batch_finished total_grouped_files={total_agrupados}",
        extra={"status_code": 200},
    )


if __name__ == "__main__":
    if Config.AMBIENTE == "DEV":
        agrupar_arquivos_locais()
    else:
        agrupar_arquivos_gcs()