from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.logging_config import install_access_log_redaction
from app.routes import approvals, workflows

install_access_log_redaction()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    install_access_log_redaction()
    yield


app = FastAPI(title="Secure Sequential E-Approval Demonstrator", lifespan=lifespan)
app.include_router(workflows.router)
app.include_router(approvals.router)


@app.get("/health")
def health():
    """Simple check that the application is running."""
    return {"status": "ok"}
