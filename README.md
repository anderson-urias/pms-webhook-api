# Predicta API Webhooks

API de ingestao de webhooks de PMS hoteleiro.
Projeto focado em seguranca, rastreabilidade e simplicidade de operacao.

## O que este projeto faz

1. Recebe webhook via FastAPI.
2. Valida autenticacao por X-API-Key (multi-tenant).
3. Aplica rate limit e idempotencia.
4. Salva cada evento bruto na camada Bronze (disco local em DEV ou GCS em PROD).
5. Executa um job de consolidacao que agrupa varios .json em .jsonl por particao.

## Arquitetura em linguagem simples

Existem dois componentes principais:

1. API online (Cloud Run Service)
	Recebe eventos em tempo real e grava rapido, sem processamento pesado.

2. Job noturno (Cloud Run Job)
	Roda separado, busca arquivos .json e gera lotes .jsonl para consumo analitico.

Essa separacao reduz risco operacional: a API continua rapida mesmo com alto volume.

## Estrutura principal do repositorio

1. main.py
	Inicializacao do app, middleware de observabilidade e registro de rotas.

2. routes/
	Endpoints de entrada de webhook.

3. dependencies.py
	Idempotencia em memoria e validacao de API key com cache de clientes.

4. services/
	Configuracao de ambiente, logger, persistencia local/GCS, limiter e adapter de despacho.

5. run_pipeline.py
	Consolidacao de arquivos bronze em JSONL.

6. tests/
	Suite automatizada com cenarios de seguranca e regressao.

## Como rodar localmente

1. Criar e ativar ambiente virtual:

```bash
python -m venv venv
source venv/bin/activate
```

2. Instalar dependencias:

```bash
pip install -r requirements.txt
```

3. Subir a API:

```bash
uvicorn main:app --reload
```

4. Acessar documentacao interativa:

```text
http://localhost:8000/docs
```

## Variaveis de ambiente importantes

Configure no .env (ou no Cloud Run):

1. AMBIENTE
	DEV ou PROD.

2. AUTH_ENABLED
	Liga/desliga autenticacao por chave.

3. RATE_LIMIT
	Exemplo: 30/minute ou 50/minute.

4. MAX_PAYLOAD_SIZE
	Limite maximo de payload em bytes.

5. IDEMPOTENCY_ENABLED e IDEMPOTENCY_TTL_SECONDS
	Controle de reenvio duplicado.

6. CLIENTES_CACHE_REFRESH_SECONDS
	Janela de refresh do cache de clientes.

7. LOG_LEVEL
	Exemplo: INFO, WARNING, ERROR.

8. LOG_FORMAT
	json (recomendado) ou text.

9. GCP_PROJECT_ID, GCS_BUCKET_NAME_BRONZE, GCS_PATH_BRONZE_RAW
	Necessario para ambiente PROD com GCS.

## Como fazer manutencao (onde mexer)

### 1. Adicionar novo evento de webhook

1. Criar nova rota em routes/ (pode copiar o padrao de checkout).
2. Registrar router no main.py.
3. Garantir testes do novo endpoint em tests/.

### 2. Cadastrar novo hotel

1. Editar clientes.json.
2. Inserir nova chave com hotel_id e ativo=true.
3. Validar com chamada de teste no endpoint.

### 3. Ajustar limites de seguranca

1. Alterar RATE_LIMIT no ambiente.
2. Alterar MAX_PAYLOAD_SIZE no ambiente.
3. Rodar testes para confirmar comportamento esperado.

### 4. Trocar comportamento de persistencia

1. O adapter esta em services/despachante_eventos.py.
2. Implementacoes atuais: services/salvar_no_disco.py e services/salvar_no_gcs.py.

## Logs JSON: como monitorar na pratica

### 1. O que cada log carrega

Com LOG_FORMAT=json, cada linha inclui campos de diagnostico como:

1. timestamp_utc
2. level
3. logger
4. message
5. request_id
6. hotel_id
7. evento
8. status_code
9. duration_ms
10. error_type

Isso permite rastrear uma requisicao de ponta a ponta pelo request_id.

### 2. Eventos principais para observar

API:

1. http_request_started
2. http_request_finished
3. checkout_validated
4. checkout_idempotent_replay
5. checkout_dispatch_failed
6. auth_invalid_api_key
7. auth_clients_registry_unavailable

Job:

1. local_batch_started / local_batch_finished
2. gcs_batch_started / gcs_batch_finished
3. local_partition_batch_failed
4. gcs_partition_batch_failed

### 3. Filtros uteis no Google Cloud Logging

Erros da API:

```text
resource.type="cloud_run_revision"
resource.labels.service_name="predicta-api-service"
jsonPayload.level="ERROR"
```

Falha de despacho:

```text
resource.type="cloud_run_revision"
resource.labels.service_name="predicta-api-service"
jsonPayload.message="checkout_dispatch_failed"
```

Rastrear uma requisicao por request_id:

```text
resource.type="cloud_run_revision"
resource.labels.service_name="predicta-api-service"
jsonPayload.request_id="SEU_REQUEST_ID"
```

### 4. Recomendacao de monitoramento

Criar metricas baseadas em log para:

1. taxa de erro por minuto (level=ERROR)
2. contagem de checkout_dispatch_failed
3. contagem de auth_invalid_api_key
4. latencia (duration_ms de http_request_finished)

Criar alertas para:

1. pico de erro por 5 minutos
2. p95 de latencia acima do limite
3. falhas do job noturno

## Testes automatizados

Use sempre o Python do venv:

```bash
./venv/bin/python -m pytest tests/ -v
```

Por que assim?

1. garante uso do ambiente correto
2. evita erro de comando pytest ausente no sistema

## CI/CD (Cloud Build + Cloud Run)

Arquivo de esteira: cloudbuild.yaml.

Fluxo atual:

1. CI: instala dependencias e roda testes com pytest.
2. CD: build da imagem Docker.
3. CD: push para Artifact Registry.
4. CD: deploy do Cloud Run Service com variaveis de ambiente.

Se os testes falharem, o deploy nao acontece.

Observacao: a esteira atual publica a API (Cloud Run Service). O agendamento/execucao do job noturno de consolidacao deve ser gerenciado separadamente no Cloud Run Jobs.

## Como fazer release com seguranca

1. Rodar testes localmente.
2. Abrir PR com descricao clara do impacto.
3. Fazer merge na main somente com CI verde.
4. Validar logs apos deploy (erros, latencia e request_id).

## Troubleshooting rapido

1. 401/403 inesperado
	Verificar clientes.json, AUTH_ENABLED e logs auth_invalid_api_key/auth_blocked_hotel.

2. 413 payload grande
	Verificar MAX_PAYLOAD_SIZE e tamanho real do body.

3. 429 rate limit
	Verificar RATE_LIMIT e picos de origem.

4. 500 no despacho
	Verificar checkout_dispatch_failed e logs de salvar_no_gcs/salvar_no_disco.

5. Job sem consolidar arquivos
	Verificar local_batch_base_path_missing ou gcs_batch_no_pending_files.

## Boas praticas para o time

1. Nao colocar segredo hardcoded no codigo.
2. Nao logar payload sensivel em texto puro.
3. Sempre correlacionar incidente usando request_id.
4. Manter README atualizado quando mudar comportamento operacional.
