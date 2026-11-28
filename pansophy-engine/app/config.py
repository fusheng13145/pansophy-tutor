"""引擎配置：全部从环境变量 / .env 读取，敏感值不写日志、不回显。

模型调用以云端 OpenAI 兼容 API 为默认通道；云端不可用时可显式降级到本机 Ollama
（同样走 OpenAI 兼容端点，对话 / 嵌入分模型配置）。降级是配置项而非写死分支，
便于按环境关闭或替换。
"""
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

    # 对话大模型（T2.2 抽取 / T3.4 生成 / T6.1 HyDE）：默认云端 OpenAI 兼容 /v1/chat/completions
    # base_url 带不带 /v1 均可，最终由 app.common.api_endpoint 统一归一
    llm_base_url: str = 'https://api.deepseek.com'
    llm_api_key: str = ''
    llm_model: str = 'deepseek-flash'
    llm_timeout: float = 60.0
    llm_temperature: float = 0.1
    llm_max_tokens: int = 4096

    # 知识点抽取：单段送模型的字符上限，超长章节回退按块调用
    extract_max_chars: int = 2000

    # 嵌入向量化（T3.1）：默认云端 OpenAI 兼容 /v1/embeddings，端点与对话模型可指向不同服务商
    # 当前选型：硅基流动 BAAI/bge-m3（1024 维、免费），与 EMBEDDING_DIMENSIONS 默认值一致
    embedding_base_url: str = 'https://api.siliconflow.cn/v1'
    embedding_api_key: str = ''
    embedding_model: str = 'BAAI/bge-m3'
    embedding_dimensions: int = 1024
    embedding_batch_size: int = 32
    embedding_min_score: float = 0.0
    embedding_timeout: float = 30.0

    # ===== 本机 Ollama 降级通道（默认开启；云端失败时使用）=====
    # 只走 OpenAI 兼容端点（/v1/chat/completions、/v1/embeddings），不引入 Ollama 私有 SDK。
    # 对话与嵌入必须分模型：qwen2.5:7b-instruct 负责对话 / 抽取，bge-m3 负责 1024 维嵌入。
    model_fallback_enabled: bool = True
    ollama_base_url: str = 'http://127.0.0.1:11434/v1'
    ollama_api_key: str = 'ollama'
    ollama_llm_model: str = 'qwen2.5:7b-instruct'
    ollama_llm_timeout: float = 180.0
    ollama_embedding_model: str = 'bge-m3'
    ollama_embedding_timeout: float = 120.0
    ollama_embedding_batch_size: int = 8

    # 混合检索（T3.2）：关键词 BM25 路 + 向量路，RRF 倒数排名融合
    retrieval_top_k: int = 5
    keyword_top_k: int = 5
    vector_top_k: int = 5
    rrf_k: int = 60
    keyword_weight: float = 0.4
    vector_weight: float = 0.6
    # 候选重排（T6.2 改进后落地）：协议已保留，但默认关闭。清洗后 A/B 显示轻量词面
    # 重排在 Top-5 上无稳定增益，故不默认启用；需要时可切到神经重排或开启本实现。
    rerank_enabled: bool = False
    rerank_candidates: int = 15
    answer_context_top_k: int = 5
    # 索引快照（T6.6 可复现性）：内存索引重启后从本地快照恢复；data/ 不入库
    index_snapshot_path: str = 'data/index_snapshot.json.gz'
    index_snapshot_enabled: bool = True

    # HyDE 查询扩展（T6.1）：默认关闭，开启后模型故障回退原问题，不阻断基础链路
    hyde_enabled: bool = False
    hyde_max_chars: int = 200
    hyde_temperature: float = 0.3
    hyde_max_tokens: int = 300

    def missing_primary_model_config(self) -> list[str]:
        """云端主通道缺失项（只含变量名，不含取值）。"""
        required = (
            ('LLM_API_KEY', self.llm_api_key),
            ('LLM_BASE_URL', self.llm_base_url),
            ('LLM_MODEL', self.llm_model),
            ('EMBEDDING_API_KEY', self.embedding_api_key),
            ('EMBEDDING_BASE_URL', self.embedding_base_url),
            ('EMBEDDING_MODEL', self.embedding_model),
        )
        return [name for name, value in required if not value]

    def missing_fallback_model_config(self) -> list[str]:
        """Ollama 降级通道缺失项；降级关闭时返回空列表。"""
        if not self.model_fallback_enabled:
            return []
        required = (
            ('OLLAMA_BASE_URL', self.ollama_base_url),
            ('OLLAMA_LLM_MODEL', self.ollama_llm_model),
            ('OLLAMA_EMBEDDING_MODEL', self.ollama_embedding_model),
        )
        return [name for name, value in required if not value]

    def model_config_status(self) -> dict:
        """返回主 / 备通道状态，供 /health 与启动日志使用（不含密钥取值）。"""
        primary_missing = self.missing_primary_model_config()
        fallback_missing = self.missing_fallback_model_config()
        primary_ok = not primary_missing
        fallback_ok = self.model_fallback_enabled and not fallback_missing
        return {
            'ok': primary_ok or fallback_ok,
            'active': 'primary' if primary_ok else ('ollama' if fallback_ok else 'none'),
            'primary': {'ok': primary_ok, 'missing': primary_missing},
            'fallback': {
                'enabled': self.model_fallback_enabled,
                'ok': fallback_ok,
                'missing': fallback_missing,
            },
        }


settings = Settings()
