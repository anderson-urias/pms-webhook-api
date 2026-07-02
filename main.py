from fastapi import FastAPI
import uvicorn
import os
from datetime import datetime, timezone

# Importamos o roteador que acabamos de criar
from routes import checkout

app = FastAPI(title="API Carteiro - Produção Modular")

# Plugamos as rotas de checkout no app principal
app.include_router(checkout.router)


@app.get("/teste")
def healthcheck():
    return {"status": "ok", "timestamp_utc": datetime.now(timezone.utc).isoformat()}

if __name__ == "__main__":
    porta = int(os.getenv("PORT", 8000))
    uvicorn.run("main:app", host="0.0.0.0", port=porta, reload=True)