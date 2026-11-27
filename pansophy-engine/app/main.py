"""AI 引擎入口：RAG 与 KG 同进程，模块内按 rag/、kg/ 包隔离。"""
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.common.contract import EngineResponse
from app.config import settings
from app.ingest.routes import router as ingest_router
from app.kg.review import KgValidationError
from app.kg.routes import router as kg_router
from app.rag.routes import router as qa_router

app = FastAPI(title='pansophy-engine', version='0.1.0')
app.include_router(ingest_router, prefix='/api/v1/ingest')
app.include_router(kg_router, prefix='/api/v1/kg')
app.include_router(qa_router, prefix='/api/v1/rag')


@app.exception_handler(KgValidationError)
async def validation_handler(request: Request, exc: KgValidationError):
    """图谱人工维护的领域校验失败按 400 返回，区别于引擎不可用降级。"""
    body = EngineResponse(code=400, message=str(exc), mode='FULL')
    return JSONResponse(status_code=400, content=body.model_dump())


@app.exception_handler(Exception)
async def unavailable_handler(request: Request, exc: Exception):
    """未捕获异常统一按 503 降级契约返回，不伪装成功（需求 7.3）。"""
    body = EngineResponse(
        code=503,
        message='引擎暂时不可用，已降级',
        mode='UNAVAILABLE',
    )
    return JSONResponse(status_code=503, content=body.model_dump())


@app.get('/health')
async def health():
    return {'status': 'UP', 'port': settings.engine_port}


@app.get('/api/v1/rag/ping')
async def rag_ping():
    return EngineResponse(message='engine pong')
