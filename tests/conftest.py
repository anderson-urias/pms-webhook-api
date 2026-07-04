import pytest
from fastapi.testclient import TestClient

from main import app
from services.env_config import Config

@pytest.fixture
def client():
    """Retorna um cliente de teste FastAPI."""
    return TestClient(app)


@pytest.fixture
def cabecalhos_validos():
    """Retorna headers de autenticacao validos."""
    return {"x-api-key": "senha-hmax-123"}


@pytest.fixture(autouse=True)
def isolamento_de_ambiente(monkeypatch, tmp_path):
    """Forca ambiente DEV e base de arquivos temporaria por teste."""
    monkeypatch.setattr(Config, "AMBIENTE", "DEV")
    monkeypatch.setattr(Config, "BASE_DIR", tmp_path)