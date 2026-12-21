"""Document Intelligence 配置（DI_* 环境变量）。"""
import os

DI_ENABLED = os.getenv("DI_ENABLED", "true").lower() == "true"
DI_DATABASE_URL = os.getenv("DI_DATABASE_URL", "postgresql+psycopg://di_app@WeKnora-postgres:5432/document_intelligence")
# 管理接口写操作鉴权；未设置时仅开发模式放行并打警告
DI_ADMIN_TOKEN = os.getenv("DI_ADMIN_TOKEN", "")
# 检索模式: native / tag_scoped / profile_scoped / profile_augmented
DI_RETRIEVAL_MODE = os.getenv("DI_RETRIEVAL_MODE", "native")
DI_TOP_K = int(os.getenv("DOCUMENT_RETRIEVAL_TOP_K", "5"))
DI_AI_ENRICHMENT_ENABLED = os.getenv("DI_AI_ENRICHMENT_ENABLED", "true").lower() == "true"
DI_EXAMPLE_QUESTION_ENABLED = os.getenv("DI_EXAMPLE_QUESTION_ENABLED", "true").lower() == "true"
DI_SUMMARY_RETRIEVAL_ENABLED = os.getenv("DI_SUMMARY_RETRIEVAL_ENABLED", "true").lower() == "true"
DI_INDEX_BATCH_SIZE = int(os.getenv("DI_INDEX_BATCH_SIZE", "32"))
# 语义索引默认降级开关（embedding 服务不可用时 A/B 通道仍可用）
DI_VECTOR_ENABLED = os.getenv("DI_VECTOR_ENABLED", "true").lower() == "true"
# 文档同步失败时的安全阈值：返回文档数突降超过该比例则不视为删除
SYNC_DROP_RATIO_GUARD = float(os.getenv("DI_SYNC_DROP_RATIO_GUARD", "0.5"))

# RRF 融合参数
RRF_K = 60
CHANNEL_WEIGHTS = {
    "entity": float(os.getenv("DI_W_ENTITY", "0.35")),
    "keyword": float(os.getenv("DI_W_KEYWORD", "0.30")),
    "summary": float(os.getenv("DI_W_SUMMARY", "0.20")),
    "example_question": float(os.getenv("DI_W_QUESTION", "0.15")),
}
