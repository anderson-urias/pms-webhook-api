from services.env_config import Config
from services.logger_config import setup_logger
from services.salvar_no_disco import salvar_no_disco
from services.salvar_no_gcs import salvar_no_gcs

logger = setup_logger("pipeline.services.despachante_eventos")

def despachar_evento(
    raw_body: bytes, 
    metadata: dict, 
    request_id: str, 
    evento: str, 
    hotel_id: str = "desconhecido"
) -> dict:
    """
    Despachante de Eventos (Padrão Adapter).
    Atua como um guarda de trânsito, roteando o evento para o mecanismo 
    de persistência adequado com base no ambiente configurado (DEV ou PROD).
    """
    
    if Config.AMBIENTE == "PROD":
        # Ambiente de Produção (Google Cloud)
        # Atualmente aponta para o GCS, mas futuramente mudaremos apenas aqui para o Google Pub/Sub
        logger.info(f"[Hotel: {hotel_id}] Despachando evento '{evento}' para infraestrutura de nuvem (PROD)")
        return salvar_no_gcs(raw_body, metadata, request_id, evento, hotel_id)
        
    else:
        # Ambiente de Desenvolvimento/Local (DEV)
        # Envia para a nossa lógica de Micro-Batching com append em arquivo único .jsonl
        logger.debug(f"[Hotel: {hotel_id}] Despachando evento '{evento}' para o lote em disco local (DEV)")
        return salvar_no_disco(raw_body, metadata, request_id, evento, hotel_id)