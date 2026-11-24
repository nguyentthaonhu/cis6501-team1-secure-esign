from fastapi import FastAPI

from app.routes import approvals, workflows

app = FastAPI(title="Secure Sequential E-Approval Demonstrator")
app.include_router(workflows.router)
app.include_router(approvals.router)


@app.get("/health")
def health():
    """Simple check that the application is running."""
    return {"status": "ok"}
