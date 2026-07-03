import json
from datetime import datetime, timezone
import pytest

from main import app
from dependencies import verificar_api_key
from services.env_config import Config

ENDPOINT = "/webhook/checkout"
HOTEL_TEST_ID = "hotel_fake_456"

@pytest.fixture(autouse=True)
def override_api_key():
    """
    [AULA DE FASTAPI] Dependency Overrides
    Garante que a dependência de validação de API Key retorne sempre
    um ID de hotel fixo para o teste, isolando o teste do arquivo clientes.json real.
    """
    app.dependency_overrides[verificar_api_key] = lambda: HOTEL_TEST_ID
    yield
    # Limpa o override após o término do teste para não afetar outros arquivos
    app.dependency_overrides.clear()


def test_arquitetura_particionamento_landing_zone(client, cabecalhos_validos):
    """
    Testa se o fluxo da API cria a estrutura correta de pastas (Hive Partitioning)
    e se o arquivo único (.json) contém os metadados e o payload corretos.
    """
    payload_envio = {
        "guest_name": "Antonio Bandeiras",
        "total_amount": 1250.45,
        "room_number": "302"
    }
    
    # 1. Dispara o Webhook para o nosso cliente virtual da API
    response = client.post(ENDPOINT, json=payload_envio, headers=cabecalhos_validos)
    
    # Valida se a API aceitou com sucesso (Status 200 ou 202)
    assert response.status_code in [200, 202]
    
    dados_resposta = response.json()
    assert dados_resposta["status"] == "accepted"
    
    # Pescamos o UUID único gerado pela API para esta requisição
    request_id = dados_resposta["request_id"]
    
    # 2. Monta o caminho que a API DEVERIA ter criado no sistema de arquivos temporário
    hoje = datetime.now(timezone.utc)
    ano = hoje.strftime("%Y")
    mes = hoje.strftime("%m")
    dia = hoje.strftime("%d")
    
    base_path = Config.GCS_PATH_BRONZE_RAW.strip("/")
    
    # IMPORTANTE: Config.BASE_DIR foi mockado no conftest.py para apontar para a pasta limpa tmp_path!
    caminho_esperado = (
        Config.BASE_DIR /
        base_path /
        f"hotel_id={HOTEL_TEST_ID}" /
        f"evento=checkout" /
        f"ano={ano}" /
        f"mes={mes}" /
        f"dia={dia}" /
        f"{request_id}.json"
    )
    
    # 3. VALIDAÇÃO DE INFRAESTRUTURA: O arquivo físico realmente nasceu no lugar certo?
    assert caminho_esperado.exists(), f"O arquivo deveria ter sido criado em: {caminho_esperado}"
    
    # 4. VALIDAÇÃO DE DADOS: O conteúdo dentro do arquivo está correto e íntegro?
    with open(caminho_esperado, "r", encoding="utf-8") as f:
        conteudo_salvo = json.load(f)
        
    assert "metadata" in conteudo_salvo
    assert "payload" in conteudo_salvo
    
    # Checa a rastreabilidade nos metadados unificados
    assert conteudo_salvo["metadata"]["request_id"] == request_id
    assert conteudo_salvo["metadata"]["hotel_id"] == HOTEL_TEST_ID
    assert conteudo_salvo["metadata"]["evento"] == "checkout"
    
    # Checa se os dados do payload original não foram corrompidos no processo
    assert conteudo_salvo["payload"]["guest_name"] == "Antonio Bandeiras"
    assert conteudo_salvo["payload"]["total_amount"] == 1250.45
    assert conteudo_salvo["payload"]["room_number"] == "302"
