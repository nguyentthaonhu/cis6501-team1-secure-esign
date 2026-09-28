from fastapi import FastAPI

app = FastAPI(title="Secure Sequential E-Approval Demonstrator")


@app.get("/health")
def health():
    """Simple check that the application is running."""
    return {"status": "ok"}
