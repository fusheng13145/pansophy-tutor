"""引擎配置：全部从环境变量 / .env 读取，敏感值不写日志、不回显。

模型能力统一经云端 OpenAI 兼容 API 调用，不提供本地推理后端；对话与嵌入各自独立配置
端点、密钥与型号，便于更换兼容服务商而不改动链路。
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

    # 对话大模型（T2.2 抽取 / T3.4 生成 / T6.1 HyDE）：云端 OpenAI 兼容 /v1/chat/completions
    # base_url 带不带 /v1 均可，最终由 app.common.api_endpoint 统一归一
    llm_base_url: str = 'https://api.deepseek.com'
    llm_api_key: str = ''
    llm_model: str = 'deepseek-flash'
    llm_timeout: float = 60.0
    llm_temperature: float = 0.1
    llm_max_tokens: int = 4096

    # 知识点抽取：单段送模型的字符上限，超长章节回退按块调用
    extract_max_chars: int = 2000

    # 嵌入向量化（T3.1）：云端 OpenAI 兼容 /v1/embeddings，端点与对话模型可指向不同服务商
    # 当前选型：硅基流动 BAAI/bge-m3（1024 维、免费），与 EMBEDDING_DIMENSIONS 默认值一致
    embedding_base_url: str = 'https://api.siliconflow.cn/v1'
    embedding_api_key: str = ''
    embedding_model: str = 'BAAI/bge-m3'
    embedding_dimensions: int = 1024
    embedding_batch_size: int = 32
    embedding_min_score: float = 0.0
    embedding_timeout: float = 30.0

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

    def missing_model_config(self) -> list[str]:
        """返回缺失的模型 API 配置项名（只含变量名，不含取值），供启动校验与 /health 透出。"""
        required = (
            ('LLM_API_KEY', self.llm_api_key),
            ('LLM_BASE_URL', self.llm_base_url),
            ('LLM_MODEL', self.llm_model),
            ('EMBEDDING_API_KEY', self.embedding_api_key),
            ('EMBEDDING_BASE_URL', self.embedding_base_url),
            ('EMBEDDING_MODEL', self.embedding_model),
        )
        return [name for name, value in required if not value]


settings = Settings()
