"""AI 引擎入口：RAG 与 KG 同进程，模块内按 rag/、kg/ 包隔离。"""
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.common.contract import EngineResponse
from app.config import settings
from app.ingest.routes import router as ingest_router
from app.kg.review import KgValidationError
from app.kg.routes import router as kg_router
from app.kg.llm import LlmUnavailableError
from app.rag.embedding import EmbeddingUnavailableError
from app.rag.index_store import index_status, restore_indexes
from app.rag.routes import router as qa_router

logger = logging.getLogger('pansophy.engine')


@asynccontextmanager
async def lifespan(app: FastAPI):
    """启动即校验模型通道：主 / 备至少一条可用即可；不可用只告警不阻断启动。"""
    status = settings.model_config_status()
    restored = restore_indexes()
    if restored:
        logger.info('检索索引就绪：快照恢复 %s 条记录', restored)
    elif index_status()['snapshot_error']:
        logger.error('检索索引不可用：%s；课程问答将明确返回 503，不会伪装成“无依据”', index_status()['snapshot_error'])
    else:
        logger.warning('检索索引为空：尚未入库或复制索引快照；课程问答将明确返回 503')
    if not status['ok']:
        logger.error(
            '模型通道均不可用（云端缺失：%s；Ollama 缺失：%s）；问答与入库将按不可用降级',
            '、'.join(status['primary']['missing']) or '无',
            '、'.join(status['fallback']['missing']) or '无',
        )
    else:
        logger.info(
            '模型通道就绪：active=%s；云端 llm=%s embedding=%s；Ollama 降级=%s（llm=%s embedding=%s）',
            status['active'],
            settings.llm_model,
            settings.embedding_model,
            status['fallback']['enabled'],
            settings.ollama_llm_model,
            settings.ollama_embedding_model,
        )
    yield


app = FastAPI(title='pansophy-engine', version='0.1.0', lifespan=lifespan)
app.include_router(ingest_router, prefix='/api/v1/ingest')
app.include_router(kg_router, prefix='/api/v1/kg')
app.include_router(qa_router, prefix='/api/v1/rag')


@app.exception_handler(EmbeddingUnavailableError)
async def embedding_unavailable_handler(request: Request, exc: EmbeddingUnavailableError):
    """嵌入链路不可用按 503 返回，并带上游原因（余额 / 鉴权 / 限流），不落到通用兜底文案。"""
    body = EngineResponse(code=503, message=f'嵌入模型不可用：{exc}', mode='UNAVAILABLE')
    return JSONResponse(status_code=503, content=body.model_dump())


@app.exception_handler(LlmUnavailableError)
async def llm_unavailable_handler(request: Request, exc: LlmUnavailableError):
    """未被路由局部捕获的对话链路异常同样透出原因，避免"引擎暂时不可用"掩盖真实故障点。"""
    body = EngineResponse(code=503, message=f'对话模型不可用：{exc}', mode='UNAVAILABLE')
    return JSONResponse(status_code=503, content=body.model_dump())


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
    status = settings.model_config_status()
    return {
        'status': 'UP',
        'port': settings.engine_port,
        'model_config': status,
        'index': index_status(),
    }


@app.get('/api/v1/rag/ping')
async def rag_ping():
    return EngineResponse(message='engine pong')
