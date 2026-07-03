from fastapi import FastAPI
import uvicorn
import os
from datetime import datetime, timezone

# --- IMPORTAÇÕES DO RATE LIMITER (SLOWAPI) ---
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from services.limiter import limiter

# Importamos o roteador que acabamos de criar
from routes import checkout

app = FastAPI(title="API Carteiro - Produção Modular")

# --- ATIVANDO O ESCUDO DO SLOWAPI NO APP ---
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# Plugamos as rotas de checkout no app principal
app.include_router(checkout.router)


@app.get("/teste")
def healthcheck():
    return {"status": "ok", "timestamp_utc": datetime.now(timezone.utc).isoformat()}

if __name__ == "__main__":
    porta = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=porta, reload=True)