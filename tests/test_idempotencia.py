import pytest
from main import app
from dependencies import verificar_api_key
from services.env_config import Config

ENDPOINT = "/webhook/checkout"
HOTEL_TEST_ID = "hotel_fake_idemp"

@pytest.fixture(autouse=True)
def override_api_key():
    """Isola o teste forçando a autenticação de um hotel fake."""
    app.dependency_overrides[verificar_api_key] = lambda: HOTEL_TEST_ID
    yield
    app.dependency_overrides.clear()


def test_idempotencia_processamento_duplicado(client, cabecalhos_validos):
    """
    Testa se a API reconhece o reenvio da mesma Idempotency-Key
    e devolve o mesmo Request ID sem reprocessar o payload.
    """
    # Adicionamos a chave de idempotência aos cabeçalhos normais da requisição
    headers_com_idempotencia = cabecalhos_validos.copy()
    chave_unica = "chave-idempotencia-abc-123"
    headers_com_idempotencia["Idempotency-Key"] = chave_unica
    
    payload = {
        "guest_name": "Maria Silva",
        "total_amount": 500.00
    }

    # --- PRIMEIRO ENVIO (O Original) ---
    response_1 = client.post(ENDPOINT, json=payload, headers=headers_com_idempotencia)
    assert response_1.status_code in [200, 202]
    
    dados_1 = response_1.json()
    assert dados_1["idempotent_replay"] is False # Confirma que é a primeira vez
    request_id_original = dados_1["request_id"]


    # --- SEGUNDO ENVIO (O Reenvio Acidental/Clonado) ---
    # Simulamos o PMS do hotel a mandar exatamente a mesma requisição logo a seguir
    response_2 = client.post(ENDPOINT, json=payload, headers=headers_com_idempotencia)
    assert response_2.status_code in [200, 202]
    
    dados_2 = response_2.json()
    assert dados_2["idempotent_replay"] is True # A API tem que sinalizar que percebeu a repetição!
    assert dados_2["request_id"] == request_id_original # O UUID devolvido TEM que ser o do primeiro envio


def test_idempotencia_chaves_diferentes_geram_pedidos_diferentes(client, cabecalhos_validos):
    """
    Garante que se o hotel mandar duas chaves de idempotência diferentes,
    a API trata-os como eventos totalmente distintos e independentes.
    """
    payload = {"guest_name": "Carlos", "total_amount": 100.0}

    # Envio A
    headers_a = cabecalhos_validos.copy()
    headers_a["Idempotency-Key"] = "chave-A-999"
    resp_a = client.post(ENDPOINT, json=payload, headers=headers_a).json()

    # Envio B
    headers_b = cabecalhos_validos.copy()
    headers_b["Idempotency-Key"] = "chave-B-888"
    resp_b = client.post(ENDPOINT, json=payload, headers=headers_b).json()

    # Nenhum deles pode ser um replay
    assert resp_a["idempotent_replay"] is False
    assert resp_b["idempotent_replay"] is False
    # Os UUIDs gerados devem ser obrigatoriamente diferentes
    assert resp_a["request_id"] != resp_b["request_id"]


def test_idempotencia_desativada_por_variavel_de_ambiente(client, cabecalhos_validos, monkeypatch):
    """
    Garante que se desligarmos a feature no .env, a API ignora a chave 
    e processa tudo de forma independente.
    """
    # Usamos o Tribunal (monkeypatch) para forçar o desligamento da feature
    monkeypatch.setattr(Config, "IDEMPOTENCY_ENABLED", False)

    headers = cabecalhos_validos.copy()
    headers["Idempotency-Key"] = "chave-ignorada-000"
    payload = {"guest_name": "Ana", "total_amount": 200.0}

    # Mandamos duas vezes
    resp_1 = client.post(ENDPOINT, json=payload, headers=headers).json()
    resp_2 = client.post(ENDPOINT, json=payload, headers=headers).json()

    # Como a feature está desligada, a API deve tratar ambos como requisições originais (False)
    assert resp_1["idempotent_replay"] is False
    assert resp_2["idempotent_replay"] is False
    # E os IDs devem ser novos
    assert resp_1["request_id"] != resp_2["request_id"]