from fastapi import FastAPI

app = FastAPI(
    title="TrustShare API",
    description="Secure File-Sharing and Digital Collaboration Platform",
    version="0.1.0",
)


@app.get("/", tags=["General"])
async def root():
    return {
        "application": "TrustShare",
        "message": "Welcome to TrustShare API",
        "version": "0.1.0",
    }


@app.get("/api/v1/health", tags=["Health"])
async def health_check():
    return {
        "status": "healthy",
        "service": "TrustShare Backend",
    }
