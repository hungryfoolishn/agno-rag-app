"""FastAPI 入口：SSE 流式对话 + 会话管理。"""
import asyncio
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


def get_studio_session():
    from .document_intelligence.database import get_session
    return get_session()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global store
    store = SessionStore(settings.sqlite_path)
    if di_config.DI_ENABLED:
        try:
            from .document_intelligence.database import init_schema
            init_schema()
            from .document_intelligence.database import get_engine, init_schema
            from .document_intelligence.models import Base
            init_schema()
            Base.metadata.create_all(get_engine())
            logger.info("Document Intelligence + Studio schema ready")
        except Exception as e:
            logger.error("DI/Studio init failed: %s", e)
    yield
    tracing.flush()


app = FastAPI(title="Agno-Langfuse-WeKnora Backend", lifespan=lifespan)
if di_config.DI_ENABLED:
    from .document_intelligence.api import router as di_router

    app.include_router(di_router)

from .studio.api import router as studio_router
from .observability.run_tracker import RunTracker, set_tracker, reset_tracker

app.include_router(studio_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


class RetrievalConfig(BaseModel):
    mode: str | None = None
    kb_ids: list[str] | None = None

class ChatRequest(BaseModel):
    message: str
    session_id: str | None = None
    rag_enabled: bool = True
    retrieval: RetrievalConfig | None = None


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


class RenameBody(BaseModel):
    title: str


@app.post("/api/sessions/{session_id}/rename")
async def rename_session(session_id: str, body: RenameBody):
    store.rename_session(session_id, body.title)
    return {"ok": True}


@app.delete("/api/sessions/{session_id}")
async def delete_session(session_id: str):
    store.delete_session(session_id)
    return {"ok": True}


@app.post("/api/chat/stream")
async def chat_stream(req: ChatRequest):
    session_id = store.ensure_session(req.session_id)

    async def event_gen():
        extra_q: asyncio.Queue = asyncio.Queue()

        def emit(ev: dict):
            extra_q.put_nowait(ev if isinstance(ev, str) else json.dumps(ev, ensure_ascii=False))

        with tracing.root_span("chat", req.message, session_id=session_id) as _root:
            tracing.set_session_id(session_id)
            # AGENT_RUN 父 span（真实模型 Generation 由 OpenAI drop-in 自动产生为独立子节点）
            with tracing.agent_span("agno-agent") as agent_span:
                tracker = RunTracker(session_id=session_id, emit=emit)
                t_token = set_tracker(tracker)
                retrieval_cfg = req.retrieval or None
                ctx = {
                    "citations": [],
                    "rag_error": None,
                    "kb_ids": (retrieval_cfg.kb_ids if retrieval_cfg and retrieval_cfg.kb_ids else settings.weknora_kb_ids) or None,
                    "emit": emit,
                    "tracker": tracker,
                    "retrieval_mode": retrieval_cfg.mode if retrieval_cfg else None,
                }
                rag_ctx.set(ctx)
                emit({"type": "run_started", "query": req.message, "run_id": tracker.run_id})
                agent = build_agent(session_id, rag=req.rag_enabled)
                full_text = ""

                yield sse({"type": "session", "session_id": session_id})

                try:
                    stream = agent.arun(input=req.message, stream=True)
                    if inspect.isawaitable(stream):  # 兼容不同 agno 版本
                        stream = await stream
                    last_event = None
                    async for event in stream:
                        while not extra_q.empty():
                            yield "data: " + extra_q.get_nowait() + "\n\n"
                        last_event = event
                        evt_type = getattr(event, "event", "") or type(event).__name__
                        content = getattr(event, "content", None)
                        if evt_type in ("RunContent", "RunContentEvent") and content:
                            full_text += content
                            tracker.record_first_token()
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
                    # Drain late events from _wrap_stream / tool_completed
                    while not extra_q.empty():
                        yield "data: " + extra_q.get_nowait() + "\n\n"
                    tracing.update(agent_span, output=full_text or None, usage=usage)

                    citations = ctx["citations"] or None
                    if ctx.get("rag_error"):
                        yield sse({"type": "rag_warning", "message": f"RAG 检索失败: {ctx['rag_error']}"})
                    if citations:
                        yield sse({"type": "citations", "citations": citations})
                    trace_url = tracing.current_trace_url()
                    if trace_url:
                        yield sse({"type": "trace_url", "url": trace_url})

                    user_msg_id = store.add_message(session_id, "user", req.message)
                    assistant_msg_id = store.add_message(
                        session_id,
                        "assistant",
                        full_text,
                        citations=json.dumps(citations, ensure_ascii=False) if citations else None,
                        trace_url=trace_url,
                    )
                    store.set_title_if_default(session_id, req.message)
                    # Run Snapshot（不可变执行事实）
                    run_id = None
                    try:
                        from .studio import service as studio_svc
                        lr = ctx.get("last_result") or {}
                        snapshot = {
                            "session_id": session_id,
                            "user_message_id": user_msg_id,
                            "assistant_message_id": assistant_msg_id,
                            "trace_url": trace_url or "",
                            "trace_id": (trace_url or "").rsplit("/", 1)[-1],
                            "status": "completed",
                            "original_query": req.message,
                            "requested_mode": lr.get("plan", {}).get("requested_mode"),
                            "effective_mode": lr.get("plan", {}).get("effective_mode"),
                            "scope_kb_ids": lr.get("plan", {}).get("scope", {}).get("kb_ids") or [],
                            "candidates": lr.get("plan", {}).get("candidates") or [],
                            "evidences": [
                                {"chunk_id": e.get("chunk_id"), "knowledge_id": e.get("knowledge_id"),
                                 "knowledge_title": e.get("knowledge_title"), "score": e.get("score"),
                                 "citation_no": e.get("citation_no"),
                                 "content_head": (e.get("content") or "")[:300]}
                                for e in (lr.get("evidences") or [])],
                            "citations": citations or [],
                            "diagnostics": lr.get("diagnostics") or {},
                            "elapsed_ms": lr.get("elapsed_ms") or {},
                            "answer_text": full_text,
                            "fallback_reason": (lr.get("diagnostics") or {}).get("degraded_reason"),
                            "observations": tracker.summary()["observations"],
                            "first_token_ms": tracker.summary()["first_token_ms"],
                            "model_call_count": tracker.model_calls,
                            "tool_call_count": tracker.tool_calls,
                        }
                        s2 = get_studio_session()
                        try:
                            run_id = await asyncio.to_thread(studio_svc.save_run_snapshot, s2, snapshot)
                        finally:
                            s2.close()
                    except Exception as snap_err:
                        logger.warning("run snapshot failed: %s", snap_err)
                    tracing.update(_root, output=full_text or None)
                    if run_id:
                        yield sse({"type": "run_completed", "run_id": run_id,
                                   "user_message_id": user_msg_id,
                                   "assistant_message_id": assistant_msg_id})
                    yield sse({"type": "done"})
                except Exception as e:
                    logger.exception("chat stream error")
                    tracing.update(agent_span, output=str(e), level="ERROR")
                    yield sse({"type": "error", "message": str(e)})
                finally:
                    tracing.flush()

    return StreamingResponse(
        event_gen(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
