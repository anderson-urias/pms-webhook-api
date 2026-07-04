import pytest
import re
import json
from fastapi.testclient import TestClient
from main import app

from services.env_config import Config
import dependencies

ENDPOINT = "/webhook/checkout"

PAYLOAD_BASE = {
    "guest_name": "João Silva",
    "total_amount": 150.00
}

def test_acesso_sem_api_key(client):
    response = client.post(ENDPOINT, json=PAYLOAD_BASE)
    assert response.status_code in [401, 403, 422]


def test_acesso_com_api_key_invalida(client):
    headers_falsos = {"x-api-key": "hacker-safado-999"}
    response = client.post(ENDPOINT, json=PAYLOAD_BASE, headers=headers_falsos)
    assert response.status_code in [401, 403]


def test_bloqueio_payload_gigante(client, cabecalhos_validos):
    tamanho_excedente = Config.MAX_PAYLOAD_SIZE + 10000
    texto_gigante = "A" * tamanho_excedente
    payload_malicioso = {"texto": texto_gigante}

    response = client.post(ENDPOINT, json=payload_malicioso, headers=cabecalhos_validos)

    assert response.status_code == 413
    assert response.json()["detail"] == "Payload excede limite configurado"


def test_bloqueio_rate_limit_too_many_requests(cabecalhos_validos):
    cliente_hacker = TestClient(app, client=("192.168.66.66", 12345))
    limite_str = Config.RATE_LIMIT
    match = re.search(r'\d+', limite_str)
    limite_int = int(match.group()) if match else 30

    tentativas = limite_int + 5
    atingiu_limite = False

    for i in range(tentativas):
        response = cliente_hacker.post(ENDPOINT, json=PAYLOAD_BASE, headers=cabecalhos_validos)

        if response.status_code == 429:
            atingiu_limite = True
            break

    assert atingiu_limite is True


@pytest.fixture
def preparar_cache_clientes(monkeypatch, tmp_path):
    arquivo_clientes = tmp_path / "clientes.json"
    arquivo_clientes.write_text(
        json.dumps(
            {
                "senha-hmax-123": {
                    "hotel_id": "hotel_hmax_01",
                    "ativo": True,
                }
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setattr(dependencies, "ARQUIVO_CLIENTES", arquivo_clientes)
    monkeypatch.setattr(dependencies, "CLIENTES_CACHE_REFRESH_SECONDS", 0.0)
    monkeypatch.setattr(dependencies, "_clientes_cache", {})
    monkeypatch.setattr(dependencies, "_clientes_cache_mtime", None)
    monkeypatch.setattr(dependencies, "_clientes_cache_last_check", 0.0)
    monkeypatch.setattr(dependencies, "_clientes_cache_last_valid", None)

    return arquivo_clientes


def test_cache_mantem_ultimo_snapshot_quando_json_fica_invalido(client, preparar_cache_clientes):
    response_1 = client.post(ENDPOINT, json=PAYLOAD_BASE, headers={"x-api-key": "senha-hmax-123"})
    assert response_1.status_code in [200, 202]

    preparar_cache_clientes.write_text("{", encoding="utf-8")

    response_2 = client.post(ENDPOINT, json=PAYLOAD_BASE, headers={"x-api-key": "senha-hmax-123"})
    assert response_2.status_code in [200, 202]


def test_retorna_503_quando_json_invalido_sem_snapshot_previo(client, monkeypatch, tmp_path):
    arquivo_clientes = tmp_path / "clientes.json"
    arquivo_clientes.write_text("{", encoding="utf-8")

    monkeypatch.setattr(dependencies, "ARQUIVO_CLIENTES", arquivo_clientes)
    monkeypatch.setattr(dependencies, "CLIENTES_CACHE_REFRESH_SECONDS", 0.0)
    monkeypatch.setattr(dependencies, "_clientes_cache", {})
    monkeypatch.setattr(dependencies, "_clientes_cache_mtime", None)
    monkeypatch.setattr(dependencies, "_clientes_cache_last_check", 0.0)
    monkeypatch.setattr(dependencies, "_clientes_cache_last_valid", None)

    response = client.post(ENDPOINT, json=PAYLOAD_BASE, headers={"x-api-key": "senha-hmax-123"})
    assert response.status_code == 503