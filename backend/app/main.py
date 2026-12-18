
from fastapi import FastAPI
from app.routers import tracking

app = FastAPI(
    title="Email Tracking System",
    description="Private Email Tracking API",
    version="1.0.0"
)

app.include_router(tracking.router)


@app.get("/")
async def root():
    return {
        "status": "success",
        "message": "Email Tracking System is running!"
    }


@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "service": "email-tracker-backend"
    }
