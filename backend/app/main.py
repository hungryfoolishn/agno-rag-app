"""FastAPI 入口：SSE 流式对话 + 会话管理。"""
import inspect
import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from . import tracing
from .agent import build_agent, rag_ctx
from .config import settings, RAG_ENABLED, TRACE_ENABLED
from .sessions import SessionStore
from .document_intelligence import config as di_config

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logger = logging.getLogger(__name__)

store: SessionStore | None = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global store
    store = SessionStore(settings.sqlite_path)
    if di_config.DI_ENABLED:
        try:
            from .document_intelligence.database import init_schema
            init_schema()
            logger.info("Document Intelligence schema ready")
        except Exception as e:
            logger.error("DI init failed (DI features degraded): %s", e)
    yield
    tracing.flush()


app = FastAPI(title="Agno-Langfuse-WeKnora Backend", lifespan=lifespan)
if di_config.DI_ENABLED:
    from .document_intelligence.api import router as di_router

    app.include_router(di_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None
    rag_enabled: bool = True


def sse(event: dict) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.get("/api/health")
async def health():
    return {"status": "ok"}


@app.get("/api/config")
async def config():
    return {
        "rag_available": RAG_ENABLED,
        "trace_available": TRACE_ENABLED,
        "model": settings.llm_model,
        "links": {
            "langfuse": "http://192.168.101.16:8062",
            "weknora": "http://192.168.101.16:8063",
        },
    }


@app.get("/api/sessions")
async def list_sessions():
    return store.list_sessions()


@app.get("/api/sessions/{session_id}/messages")
async def get_messages(session_id: str):
    return store.get_messages(session_id)


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    store.delete_session(session_id)
    return {"ok": True}


@app.post("/api/chat/stream")
async def chat_stream(req: ChatRequest):
    session_id = store.ensure_session(req.session_id)

    async def event_gen():
        with tracing.root_span("chat", req.message, session_id=session_id) as _root:
            tracing.set_session_id(session_id)
            with tracing.generation("agno-agent", settings.llm_model, req.message) as gen:
                ctx = {
                    "citations": [],
                    "rag_error": None,
                    "kb_ids": settings.weknora_kb_ids or None,
                }
                rag_ctx.set(ctx)
                agent = build_agent(session_id, rag=req.rag_enabled)
                full_text = ""

                yield sse({"type": "session", "session_id": session_id})

                try:
                    stream = agent.arun(input=req.message, stream=True)
                    if inspect.isawaitable(stream):  # 兼容不同 agno 版本
                        stream = await stream
                    last_event = None
                    async for event in stream:
                        last_event = event
                        evt_type = getattr(event, "event", "") or type(event).__name__
                        content = getattr(event, "content", None)
                        if evt_type in ("RunContent", "RunContentEvent") and content:
                            full_text += content
                            yield sse({"type": "token", "content": content})
                        elif evt_type in ("RunError", "RunErrorEvent"):
                            msg = getattr(event, "content", "") or "模型调用失败"
                            raise RuntimeError(msg)

                    usage = None
                    metrics = getattr(last_event, "metrics", None)
                    if metrics is not None:
                        try:
                            usage = {
                                "input": getattr(metrics, "input_tokens", None),
                                "output": getattr(metrics, "output_tokens", None),
                                "total": getattr(metrics, "total_tokens", None),
                            }
                        except Exception:
                            usage = None
                    tracing.update(gen, output=full_text or None, usage=usage)

                    citations = ctx["citations"] or None
                    if ctx.get("rag_error"):
                        yield sse({"type": "rag_warning", "message": f"RAG 检索失败: {ctx['rag_error']}"})
                    if citations:
                        yield sse({"type": "citations", "citations": citations})
                    trace_url = tracing.current_trace_url()
                    if trace_url:
                        yield sse({"type": "trace_url", "url": trace_url})

                    store.add_message(session_id, "user", req.message)
                    store.add_message(
                        session_id,
                        "assistant",
                        full_text,
                        citations=json.dumps(citations, ensure_ascii=False) if citations else None,
                        trace_url=trace_url,
                    )
                    store.set_title_if_default(session_id, req.message)
                    tracing.update(_root, output=full_text or None)
                    yield sse({"type": "done"})
                except Exception as e:
                    logger.exception("chat stream error")
                    tracing.update(gen, output=str(e), level="ERROR")
                    yield sse({"type": "error", "message": str(e)})
                finally:
                    tracing.flush()

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
