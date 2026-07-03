import pytest
from main import app
from dependencies import verificar_api_key

ENDPOINT = "/webhook/checkout"
HOTEL_TEST_ID = "hotel_fake_checkout"

@pytest.fixture(autouse=True)
def override_api_key():
    """Isola o teste forçando a autenticação de um hotel fake."""
    app.dependency_overrides[verificar_api_key] = lambda: HOTEL_TEST_ID
    yield
    app.dependency_overrides.clear()


def test_checkout_com_sucesso(client, cabecalhos_validos):
    """
    Testa o cenário ideal (Caminho Feliz):
    Envio de um webhook perfeitamente estruturado e JSON válido.
    A API deve aceitar (200 ou 202) e retornar as chaves esperadas.
    """
    payload_valido = {
        "guest_name": "Oliver Queen",
        "guest_cpf": "999.888.777-66",
        "total_amount": 8900.50,
        "data_de_saida": "2026-07-03",
        "room_number": "101"
    }

    response = client.post(ENDPOINT, json=payload_valido, headers=cabecalhos_validos)
    
    assert response.status_code in [200, 202]
    
    dados = response.json()
    assert dados["status"] == "accepted"
    assert "request_id" in dados
    assert dados["idempotent_replay"] is False
    assert "storage" in dados


def test_checkout_erro_body_vazio(client, cabecalhos_validos):
    """
    Tratamento de Exceção 1: Payload completamente vazio.
    A API deve interceptar antes de tentar processar e retornar HTTP 400.
    """
    # Enviamos content-type mas o body vai vazio (sem JSON)
    response = client.post(
        ENDPOINT, 
        content=b"", 
        headers={**cabecalhos_validos, "Content-Type": "application/json"}
    )
    
    assert response.status_code == 400
    assert response.json()["detail"] == "Body vazio"


def test_checkout_erro_json_malformado(client, cabecalhos_validos):
    """
    Tratamento de Exceção 3: String enviada não é um JSON válido.
    (Ex: esquecer de fechar uma aspa ou chave).
    A API deve registrar o erro no logger e retornar HTTP 400.
    """
    # Enviamos uma string quebrada de propósito simulando falha do sistema do hotel
    json_quebrado = '{"guest_name": "Bruce Wayne", "total_amount": 5000.00' # falta fechar o }
    
    response = client.post(
        ENDPOINT, 
        content=json_quebrado, 
        headers={**cabecalhos_validos, "Content-Type": "application/json"}
    )
    
    assert response.status_code == 400
    assert "JSON invalido" in response.json()["detail"]
