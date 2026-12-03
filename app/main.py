from fastapi import FastAPI
from app.lifecycle import lifespan
from app.api.routes import router


app = FastAPI(
    title="XAU_ScaleLab",
    version="1.0.0",
    description="Precision Through Analysis.",
    lifespan=lifespan,
)
app.include_router(router)
