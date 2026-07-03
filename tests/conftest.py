import pytest
from fastapi.testclient import TestClient

# Importamos a nossa aplicação principal e as configurações
from main import app
from services.env_config import Config

# --- FIXTURES (As Peças do Cenário) ---

@pytest.fixture
def client():
    """
    Cria um cliente virtual que consegue fazer requisições HTTP para a nossa API
    em milissegundos, sem precisar que o servidor (uvicorn) esteja ligado.
    """
    return TestClient(app)

@pytest.fixture
def cabecalhos_validos():
    """
    Retorna os headers obrigatórios para passar na porta de segurança.
    """
    return {
        "x-api-key": "senha-hmax-123"
    }

@pytest.fixture(autouse=True)
def isolamento_de_ambiente(monkeypatch, tmp_path):
    """
    [A MÁGICA DO PYTEST]
    A tag `autouse=True` obriga essa função a rodar ANTES de cada teste.
    Ela usa o `monkeypatch` para "hackear" a nossa classe Config em tempo real:
    """
    monkeypatch.setattr(Config, "AMBIENTE", "DEV")
    monkeypatch.setattr(Config, "BASE_DIR", tmp_path)