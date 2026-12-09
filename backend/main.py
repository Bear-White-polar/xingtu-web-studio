from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from routers import basic_dehaze, beauty_watermark

app = FastAPI(title="数字信号与图像处理后端 API", version="1.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Face-Detected"],
)

app.include_router(basic_dehaze.router, prefix="/api", tags=["基础增强与去雾 (B)"])
app.include_router(beauty_watermark.router, prefix="/api", tags=["美颜与水印 (C)"])
