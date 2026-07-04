# 1. Imagem Base: Usamos uma versão leve do Python
FROM python:3.14-slim

# 2. Variáveis de Ambiente para o Python não gerar arquivos .pyc e logs aparecerem na hora
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

# 3. Diretório de trabalho dentro do container
WORKDIR /app

# 4. Copia o arquivo de dependências
COPY requirements.txt .

# 5. Instala as bibliotecas
RUN pip install --no-cache-dir -r requirements.txt

# 6. Copia todo o restante do código para dentro do container
COPY . .

# 7. Define o comando que será executado quando o Cloud Run iniciar esse container
CMD ["python", "main.py"]