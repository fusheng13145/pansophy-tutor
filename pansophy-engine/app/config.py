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

    # 大模型 / 嵌入提供方。对话模型生产以云端 OpenAI 兼容 API 为主线，
    # ollama 仅为开发阶段省成本的本地替代，后期切换为 API；链路面向统一协议，不绑定本地后端。
    llm_provider: str = 'ollama'
    ollama_api_url: str = 'http://localhost:11434'
    model: str = 'deepseek-r1:8b'
    embeddings_model: str = 'nomic-embed-text:latest'
    deepseek_api_key: str = ''
    deepseek_model: str = 'deepseek-chat'
    # 云端 OpenAI 兼容端点；缺省 DeepSeek 官方，可指向其他兼容服务商（含 /v1 前缀）。
    deepseek_base_url: str = 'https://api.deepseek.com/v1'

    # 对话大模型（T2.2 抽取）：OpenAI 兼容 /v1/chat/completions
    llm_timeout: float = 180.0
    llm_temperature: float = 0.1
    llm_max_tokens: int = 4096

    # 知识点抽取：单段送模型的字符上限，超长章节回退按块调用
    extract_max_chars: int = 2000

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

    # HyDE 查询扩展（T6.1）：默认关闭，开启后模型故障回退原问题，不阻断基础链路
    hyde_enabled: bool = False
    hyde_max_chars: int = 200
    hyde_temperature: float = 0.3
    hyde_max_tokens: int = 300


settings = Settings()
