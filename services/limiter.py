# services/limiter.py
from slowapi import Limiter
from slowapi.util import get_remote_address

# Ele vai usar o IP de quem está fazendo a requisição (o servidor do hotel)
limiter = Limiter(key_func=get_remote_address)