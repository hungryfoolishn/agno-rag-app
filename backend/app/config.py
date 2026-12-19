"""集中配置：全部从环境变量读取，.env 由 compose 注入。"""
import os
from dataclasses import dataclass, field

# langfuse get_client() 从环境变量读取，这里保证注入
os.environ.setdefault("LANGFUSE_PUBLIC_KEY", os.getenv("LANGFUSE_PUBLIC_KEY", ""))
os.environ.setdefault("LANGFUSE_SECRET_KEY", os.getenv("LANGFUSE_SECRET_KEY", ""))
os.environ.setdefault("LANGFUSE_HOST", os.getenv("LANGFUSE_HOST", "http://WeKnora-langfuse-web:3000"))


@dataclass
class Settings:
    # LLM（OpenAI 兼容接口，可随时换提供商）
    llm_base_url: str = os.getenv("LLM_BASE_URL", "http://host.docker.internal:11434/v1")
    llm_api_key: str = os.getenv("LLM_API_KEY", "ollama")
    llm_model: str = os.getenv("LLM_MODEL", "qwen3.6:27b")

    # WeKnora
    weknora_base_url: str = os.getenv("WEKNORA_BASE_URL", "http://WeKnora-app:8080/api/v1")
    weknora_api_key: str = os.getenv("WEKNORA_API_KEY", "")
    # 逗号分隔的知识库 ID；留空 = 搜索租户下所有知识库
    weknora_kb_ids: list[str] = field(
        default_factory=lambda: [x.strip() for x in os.getenv("WEKNORA_KB_IDS", "").split(",") if x.strip()]
    )
    weknora_top_k: int = int(os.getenv("WEKNORA_TOP_K", "5"))

    # Langfuse
    langfuse_public_key: str = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    langfuse_secret_key: str = os.getenv("LANGFUSE_SECRET_KEY", "")
    langfuse_host: str = os.getenv("LANGFUSE_HOST", "http://WeKnora-langfuse-web:3000")
    # trace 链接对外的访问地址（浏览器可达），SDK 返回的内部地址会被替换成它
    langfuse_public_host: str = os.getenv("LANGFUSE_PUBLIC_HOST", "http://192.168.101.16:8062")

    # 存储
    sqlite_path: str = os.getenv("SQLITE_PATH", "/data/agno_app.db")


settings = Settings()

RAG_ENABLED = bool(settings.weknora_api_key)
TRACE_ENABLED = bool(settings.langfuse_public_key and settings.langfuse_secret_key)
