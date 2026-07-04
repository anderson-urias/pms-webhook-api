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
    """Roteia eventos para o backend de persistencia conforme o ambiente."""

    if Config.AMBIENTE == "PROD":
        logger.info("dispatch_event_destination_gcs", extra={"status_code": 200})
        return salvar_no_gcs(raw_body, metadata, request_id, evento, hotel_id)

    logger.info("dispatch_event_destination_disk", extra={"status_code": 200})
    return salvar_no_disco(raw_body, metadata, request_id, evento, hotel_id)