"""引擎配置：全部从环境变量 / .env 读取，敏感值不写日志、不回显。"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file='.env', extra='ignore')

    # 服务
    engine_host: str = '0.0.0.0'
    engine_port: int = 8001

    # 文档分块（字符口径）
    chunk_size: int = 500
    chunk_overlap: int = 100

    # Neo4j 图谱主存储（由引擎经 Bolt 访问）
    neo4j_uri: str = 'bolt://localhost:7687'
    neo4j_username: str = 'neo4j'
    neo4j_password: str = ''

    # 大模型 / 嵌入提供方（可插拔：ollama 本地 或 deepseek 云端兼容接口）
    llm_provider: str = 'ollama'
    ollama_api_url: str = 'http://localhost:11434'
    model: str = 'deepseek-r1:8b'
    embeddings_model: str = 'nomic-embed-text:latest'
    deepseek_api_key: str = ''
    deepseek_model: str = 'deepseek-chat'

    # 嵌入向量化（T3.1）：provider 取值 auto / ollama / fallback
    # auto：优先 Ollama，不可达时回退哈希兜底并标注降级；fallback 为确定性哈希占位向量，非语义嵌入。
    embedding_provider: str = 'auto'
    embedding_dimensions: int = 256
    embedding_min_score: float = 0.0
    embedding_timeout: float = 5.0

    # 混合检索（T3.2）：关键词 BM25 路 + 向量路，RRF 倒数排名融合
    retrieval_top_k: int = 5
    keyword_top_k: int = 5
    vector_top_k: int = 5
    rrf_k: int = 60
    keyword_weight: float = 0.4
    vector_weight: float = 0.6


settings = Settings()
