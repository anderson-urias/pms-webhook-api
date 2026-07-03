# 🏨 Predicta - API de Ingestão de Webhooks (Bronze Layer)

Esta é a porta de entrada de dados do SaaS Predicta. Trata-se de uma API construída em **FastAPI** responsável por receber, validar e armazenar com extrema resiliência os eventos (webhooks) disparados pelos sistemas de gestão dos hotéis (PMS).

## 🏛️ Arquitetura de Dados (Landing Zone)

Para garantir escala infinita e custo mínimo na nuvem, o sistema é dividido em dois processos desacoplados:

1. **A API (Cloud Run Service):** É **100% Stateless**. Ela recebe o webhook, valida a segurança (Rate Limit e Idempotência), adiciona metadados de rastreabilidade e salva um arquivo único `.json` na Camada Bronze (Google Cloud Storage ou Disco Local). O processamento leva milissegundos e a memória é liberada instantaneamente.
2. **O Lixeiro Noturno (Cloud Run Job):** O script `run_pipeline.py`. Ele roda agendado de madrugada, varre os milhares de arquivos `.json` gerados no dia, agrupa-os fisicamente por `hotel_id/evento/data` e gera um arquivo consolidado `.jsonl` super otimizado para o banco de dados analítico (BigQuery), apagando os originais em seguida. Ele é **100% agnóstico a eventos e clientes**.

---

## 🛠️ Guia de Desenvolvimento (Como modificar o sistema)

A arquitetura foi pensada para o princípio **Open/Closed**: aberta para expansão, fechada para modificação. Se precisar adicionar coisas novas, você raramente precisará alterar o que já existe.

### 1. Como adicionar um NOVO EVENTO (ex: `checkin` ou `cancelamento`)?
Graças ao roteamento dinâmico da API e ao script de agrupamento agnóstico, adicionar uma rota nova leva 2 minutos:
1. Vá na pasta `routes/` e crie um arquivo novo (ex: `cancelamento.py`). *Dica: você pode simplesmente copiar o código de `checkout.py` e mudar o nome da rota e a variável `evento = "cancelamento"`.*
2. Vá no arquivo `main.py` e registre a rota nova adicionando: `app.include_router(cancelamento.router)`.
3. **Fim.** Você não precisa alterar NADA no banco de dados, nem no Google Cloud Storage, nem no script `run_pipeline.py`. A infraestrutura criará as novas pastas `evento=cancelamento/` automaticamente.

### 2. Como cadastrar um NOVO HOTEL?
Por enquanto (fase MVP), o gerenciamento de *Tenants* é feito via arquivo de configuração.
1. Abra o arquivo `clientes.json` na raiz do projeto.
2. Adicione a chave de API segura, o `hotel_id` de faturamento e defina `"ativo": true`.
3. *Nota: Em versões futuras, isso será migrado para o Firestore com cache em memória.*

### 3. Como alterar as Regras de Infraestrutura (Limites)?
Nunca chumbe valores no código. Todas as regras de negócio de infraestrutura vivem no `.env` e são tipadas no `services/env_config.py`.
* Para aumentar o tamanho máximo de payload, altere `MAX_PAYLOAD_SIZE`.
* Para aumentar a taxa de requisições permitidas, altere `RATE_LIMIT` (ex: de `30/minute` para `100/minute`).
* Para testar localmente salvando no seu próprio HD, garanta que `AMBIENTE=DEV`.

---

## 🚀 Como rodar o projeto localmente

**1. Clone e entre na pasta:**
```bash
git clone https://github.com/seu-usuario/predicta-api.git
cd predicta-api
```

**2. Crie e ative o ambiente virtual:**

```bash
python -m venv venv
source venv/bin/activate  # No Windows: venv\Scripts\activate
```

**3. Instale as dependências:**

```bash
pip install -r requirements.txt
```

**4. Rode o servidor de desenvolvimento:**

```bash
uvicorn main:app --reload
```

Acesse `http://localhost:8000/docs` para ver o painel interativo (Swagger UI) gerado automaticamente.

---

## 🧪 Testes Automatizados

O projeto possui uma suíte rigorosa de testes blindados contra falsos positivos, simulando ataques de repetição, payload malicioso, quebra de JSON e falhas de infraestrutura.
Os testes usam `monkeypatch` para isolar a nuvem, portanto, **podem ser rodados offline sem custos**.

```bash
# Roda a suíte completa com detalhes verbosos
pytest tests/ -v
```

---

## ⚙️ Deploy (CI/CD)

O Deploy é **100% automatizado** via Google Cloud Build.
Nenhum desenvolvedor deve rodar comandos do Docker ou do GCP na sua máquina pessoal para atualizar o servidor.

Sempre que um Pull Request for aprovado ou um `git push` for feito na *branch* `main`, o Google Cloud lerá o arquivo `cloudbuild.yaml` na raiz do projeto e executará os seguintes passos:

1. Sobe um ambiente limpo.
2. Roda a suíte de Testes (abortando se algo falhar).
3. Constrói a imagem Docker baseada no `Dockerfile`.
4. Armazena no Artifact Registry.
5. Faz o Deploy transparente (Zero Downtime) no Cloud Run Service.
