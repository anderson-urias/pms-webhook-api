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
    """Simula o agrupamento no disco local (DEV)."""
    logger.info("[DEV] Iniciando agrupamento no Disco Local...")
    pasta_base = Config.BASE_DIR / Config.GCS_PATH_BRONZE_RAW.strip("/")
    
    if not pasta_base.exists():
        logger.warning(f"A pasta base {pasta_base} não existe.")
        return

    arquivos_json = list(pasta_base.rglob("*.json"))
    if not arquivos_json:
        logger.info("Nenhum arquivo .json pendente.")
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

            # Limpeza
            for arquivo_pequeno in arquivos:
                arquivo_pequeno.unlink()
                
            total_agrupados += len(arquivos)
            logger.info(f"Lote salvo: {nome_arquivo_lote.name} ({len(arquivos)} arquivos)")
        except Exception as e:
            logger.error(f"Falha na pasta {pasta}: {e}")

    logger.info(f"[DEV] Job finalizado! Total agrupado: {total_agrupados}")


def agrupar_arquivos_gcs():
    """Realiza o agrupamento oficial no Google Cloud Storage (PROD)."""
    logger.info("[PROD] Iniciando agrupamento no Google Cloud Storage...")
    client = storage.Client(project=Config.PROJECT_ID)
    bucket = client.bucket(Config.GCS_BUCKET_NAME_BRONZE)
    
    # 1. Lista TODOS os arquivos .json no bucket usando o prefixo da camada Bronze
    blobs = list(bucket.list_blobs(prefix=Config.GCS_PATH_BRONZE_RAW))
    blobs_json = [b for b in blobs if b.name.endswith('.json')]
    
    if not blobs_json:
        logger.info("Nenhum arquivo .json pendente no GCS.")
        return

    # 2. Agrupa pelo prefixo (pasta virtual do GCS)
    # Ex: data/bronze/hotel_id=123/evento=checkout/ano=2026/mes=07/dia=03/
    particoes = defaultdict(list)
    for blob in blobs_json:
        # Pega todo o caminho, removendo apenas o nome do arquivo final
        prefixo_pasta = blob.name.rsplit('/', 1)[0] + '/'
        particoes[prefixo_pasta].append(blob)

    total_agrupados = 0
    for prefixo_pasta, blobs_da_pasta in particoes.items():
        timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        id_lote = str(uuid.uuid4())[:8]
        nome_lote_gcs = f"{prefixo_pasta}consolidado_{timestamp}_{id_lote}.jsonl"
        
        lote_em_memoria = ""
        
        try:
            # 3. Baixa e concatena os arquivos pequenos
            for blob in blobs_da_pasta:
                conteudo = blob.download_as_string().decode('utf-8')
                lote_em_memoria += json.dumps(json.loads(conteudo), ensure_ascii=False) + "\n"
            
            # 4. Salva o arquivo grandão no GCS
            blob_lote = bucket.blob(nome_lote_gcs)
            blob_lote.upload_from_string(lote_em_memoria, content_type="application/jsonl")
            
            # 5. O momento da "Limpeza": Apaga os originais
            for blob in blobs_da_pasta:
                blob.delete()
                
            total_agrupados += len(blobs_da_pasta)
            logger.info(f"Lote salvo no GCS: {nome_lote_gcs} ({len(blobs_da_pasta)} arquivos)")
            
        except Exception as e:
            logger.error(f"Falha ao processar prefixo {prefixo_pasta}: {e}")

    logger.info(f"[PROD] Job finalizado! Total agrupado no GCS: {total_agrupados}")


if __name__ == "__main__":
    # O Padrão Adapter em Ação: A Inteligência do Ambiente
    if Config.AMBIENTE == "DEV":
        agrupar_arquivos_locais()
    else:
        agrupar_arquivos_gcs()