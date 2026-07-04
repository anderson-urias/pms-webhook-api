import os
from pathlib import Path

import dotenv


ROOT_DIR = Path(__file__).resolve().parent.parent
dotenv.load_dotenv(ROOT_DIR / ".env")


class Config:
    AMBIENTE = os.getenv("AMBIENTE", "DEV").upper()

    PROJECT_ID = os.getenv("GCP_PROJECT_ID")
    GCS_BUCKET_NAME_BRONZE = os.getenv("GCS_BUCKET_NAME_BRONZE")
    GCS_PATH_BRONZE_RAW = os.getenv("GCS_PATH_BRONZE_RAW", "data/bronze")

    AUTH_ENABLED = os.getenv("AUTH_ENABLED", "true").lower() == "true"
    CHAVE_API = os.getenv("CHAVE_API")

    MAX_PAYLOAD_SIZE = int(os.getenv("MAX_PAYLOAD_SIZE", "10000000"))
    IDEMPOTENCY_ENABLED = os.getenv("IDEMPOTENCY_ENABLED", "true").lower() == "true"
    IDEMPOTENCY_TTL_SECONDS = int(os.getenv("IDEMPOTENCY_TTL_SECONDS", "86400"))
    RATE_LIMIT = os.getenv("RATE_LIMIT", "30/minute")
    CLIENTES_CACHE_REFRESH_SECONDS = float(os.getenv("CLIENTES_CACHE_REFRESH_SECONDS", "2"))
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")
    LOG_FORMAT = os.getenv("LOG_FORMAT", "json")

    BASE_DIR = ROOT_DIR