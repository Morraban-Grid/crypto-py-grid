"""Application setup and HTTP routes."""

from fastapi import FastAPI

app = FastAPI(title="crypto-py-grid", description="The current price of Bitcoin in US dollars.")


@app.get("/health")
async def health() -> dict[str, str]:
    """Report that the service is running, without calling any price source."""
    return {"status": "ok"}
