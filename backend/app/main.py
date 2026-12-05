from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import analysis, athlete, goals, home, plans
from app.core.db import init_db


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="AI Coach for Coros", version="0.1.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(goals.router)
app.include_router(athlete.router)
app.include_router(plans.router)
app.include_router(home.router)
app.include_router(analysis.router)


@app.get("/health")
def health() -> dict:
    return {"status": "ok"}
