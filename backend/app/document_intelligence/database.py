"""数据库初始化与连接（幂等可重复执行）。

- 业务库：document_intelligence（与 WeKnora 核心库隔离）
- 维度探测：embedding 模型维度启动时实测，不写死
用法：python -m app.document_intelligence.database init / check
"""
import logging
import urllib.parse as urlparse

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from . import config
from .models import ALL_TABLES, Base

logger = logging.getLogger(__name__)

_engine = None
_SessionLocal = None


def get_engine():
    global _engine, _SessionLocal
    if _engine is None:
        _engine = create_engine(config.DI_DATABASE_URL, pool_pre_ping=True, pool_size=5)
        _SessionLocal = sessionmaker(bind=_engine, expire_on_commit=False)
    return _engine


def get_session():
    get_engine()
    return _SessionLocal()


def ensure_database():
    """数据库不存在时自动创建（用管理员 URL，可选）。幂等。"""
    url = config.DI_DATABASE_URL
    parts = urlparse.urlparse(url.replace("+psycopg", ""))
    dbname = parts.path.lstrip("/")
    admin_url = url.rsplit("/", 1)[0] + "/postgres"
    try:
        eng = create_engine(admin_url, pool_pre_ping=True)
        with eng.connect() as c:
            exists = c.execute(text("SELECT 1 FROM pg_database WHERE datname=:n"), {"n": dbname}).scalar()
            if not exists:
                c.execute(text("COMMIT"))
                c.execute(text(f'CREATE DATABASE "{dbname}" TEMPLATE template0'))
                logger.info("created database %s", dbname)
        eng.dispose()
    except Exception as e:
        logger.warning("ensure_database skipped: %s", e)


def init_schema():
    """幂等建表（create_all 只建缺失表）。"""
    ensure_database()
    eng = get_engine()
    with eng.connect() as c:
        c.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        c.commit()
    Base.metadata.create_all(eng)
    # 增量列迁移（create_all 不会给已存在表加列）
    from sqlalchemy import text as _text
    with eng.begin() as c:
        for ddl in (
            "ALTER TABLE studio_runs ADD COLUMN IF NOT EXISTS observations JSONB DEFAULT '[]'",
            "ALTER TABLE studio_runs ADD COLUMN IF NOT EXISTS first_token_ms INTEGER",
            "ALTER TABLE studio_runs ADD COLUMN IF NOT EXISTS model_call_count INTEGER DEFAULT 0",
            "ALTER TABLE studio_runs ADD COLUMN IF NOT EXISTS tool_call_count INTEGER DEFAULT 0",
        ):
            c.execute(_text(ddl))
    logger.info("DI schema ready (%d tables)", len(ALL_TABLES))


def probe_embedding_dimension() -> int | None:
    """实测 embedding 维度（不写死）。失败返回 None。"""
    try:
        import requests
        emb_base = os.environ.get("DI_EMBEDDING_BASE_URL", "http://host.docker.internal:11434")
        emb_model = os.environ.get("DI_EMBEDDING_MODEL", "bge-m3:latest")
        r = requests.post(f"{emb_base}/api/embeddings",
                          json={"model": emb_model, "prompt": "dim probe"}, timeout=20)
        r.raise_for_status()
        return len(r.json()["embedding"])
    except Exception as e:
        logger.warning("embedding dim probe failed: %s", e)
        return None


if __name__ == "__main__":
    import os
    import sys
    logging.basicConfig(level=logging.INFO)
    cmd = sys.argv[1] if len(sys.argv) > 1 else "init"
    if cmd == "init":
        init_schema()
        dim = probe_embedding_dimension()
        print(f"schema ready; embedding dim={dim}")
    elif cmd == "check":
        get_engine()
        with get_engine().connect() as c:
            print(c.execute(text("SELECT current_database()")).scalar())
