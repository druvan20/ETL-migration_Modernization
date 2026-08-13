from contextlib import asynccontextmanager
import logging
import os

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.Agents.analyse_code_agent import analyse_router
from app.Agents.etl_developer_agent import router as agent5_router
from app.routers.filesystem import router as filesystem_router
from app.routers.pipeline import router as pipeline_router

try:
    from app.observability import init_tracing, shutdown_tracing
except ModuleNotFoundError:
    def init_tracing() -> None:
        return None

    def shutdown_tracing() -> None:
        return None

load_dotenv()


def _configure_logging() -> None:
    level_name = os.getenv("LOG_LEVEL", "INFO").upper()
    level = getattr(logging, level_name, logging.INFO)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    logging.getLogger("app").setLevel(level)


_configure_logging()
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("event=app_startup message=MMIS API startup beginning")
    init_tracing()
    yield
    logger.info("event=app_shutdown message=MMIS API shutdown beginning")
    shutdown_tracing()


app = FastAPI(
    title="MMIS Backend",
    version="0.1.0",
    lifespan=lifespan,
)

allowed_origins = [
    origin.strip()
    for origin in os.getenv(
        "MMIS_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173",
    ).split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_headers=["*"],
    allow_methods=["*"],
    allow_origins=allowed_origins,
)

app.include_router(analyse_router)
app.include_router(agent5_router)
app.include_router(filesystem_router)
app.include_router(pipeline_router)


@app.get("/health")
def health():
    return {"status": "ok"}
