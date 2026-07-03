import pytest
import re
from fastapi.testclient import TestClient  # <-- NOVO IMPORT
from main import app                       # <-- NOVO IMPORT

from services.env_config import Config 

ENDPOINT = "/webhook/checkout"

PAYLOAD_BASE = {
    "guest_name": "João Silva",
    "total_amount": 150.00
}

def test_acesso_sem_api_key(client):
    """
    Testa se a API bloqueia requisições que não enviam o header x-api-key.
    """
    response = client.post(ENDPOINT, json=PAYLOAD_BASE)
    assert response.status_code in [401, 403, 422]


def test_acesso_com_api_key_invalida(client):
    """
    Testa o envio de uma chave de API que não existe.
    """
    headers_falsos = {"x-api-key": "hacker-safado-999"}
    response = client.post(ENDPOINT, json=PAYLOAD_BASE, headers=headers_falsos)
    assert response.status_code in [401, 403]


def test_bloqueio_payload_gigante(client, cabecalhos_validos):
    """
    Testa se a API barra payloads acima do limite em MBs configurado.
    """
    tamanho_excedente = Config.MAX_PAYLOAD_SIZE + 10000 
    texto_gigante = "A" * tamanho_excedente 
    payload_malicioso = {"texto": texto_gigante}
    
    response = client.post(ENDPOINT, json=payload_malicioso, headers=cabecalhos_validos)
    
    assert response.status_code == 413
    assert response.json()["detail"] == "Payload excede limite configurado"


def test_bloqueio_rate_limit_too_many_requests(cabecalhos_validos): # <-- Tiramos o 'client' daqui
    """
    Testa o SlowAPI de forma DINÂMICA.
    """
    # 1. CRIAMOS UM CLIENTE COM IP HACKER EXCLUSIVO!
    # Assim, quando a metralhadora atirar e o IP for bloqueado, os outros testes
    # (que usam o IP padrão 'testclient') continuarão funcionando perfeitamente.
    cliente_hacker = TestClient(app, client=("192.168.66.66", 12345))
    
    limite_str = Config.RATE_LIMIT 
    match = re.search(r'\d+', limite_str)
    limite_int = int(match.group()) if match else 30
    
    tentativas = limite_int + 5 
    atingiu_limite = False
    
    for i in range(tentativas):
        # Usamos o cliente_hacker em vez do client normal
        response = cliente_hacker.post(ENDPOINT, json=PAYLOAD_BASE, headers=cabecalhos_validos)
        
        if response.status_code == 429:
            atingiu_limite = True
            break
            
    assert atingiu_limite is True