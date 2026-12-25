"""agno Agent 构建 + WeKnora 检索工具 + Langfuse 插桩。

RAG 上下文通过 contextvar 在请求内传递：
  - agent 工具函数检索后把结构化引用写入 ctx["citations"]（SSE 展示用）
  - 检索过程记录为 Langfuse tool span
  - DI_ENABLED 时检索走 Document Intelligence 编排器（模式由服务端配置决定）
"""
import contextvars

from agno.agent import Agent
from agno.db.sqlite import SqliteDb
from agno.models.openai import OpenAIChat

from . import tracing
from .observability.model_instrumentation import InstrumentedOpenAIChat
from .observability.run_tracker import get_current_tracker
from .config import settings, RAG_ENABLED
from .weknora_client import WeKnoraClient, WeKnoraError

weknora_client = WeKnoraClient(settings.weknora_base_url, settings.weknora_api_key)

# 每次请求的 RAG 上下文（citations 收集 + kb_ids）
rag_ctx: contextvars.ContextVar = contextvars.ContextVar("rag_ctx", default=None)

SYSTEM_PROMPT = (
    "你是一个乐于助人的中文 AI 助手。"
    "如果检索工具可用，回答知识性、事实性问题前先用 weknora_search 工具检索知识库；"
    "回答时依据检索到的内容，并在引用的句子后标注来源编号，如 [1]、[2]，编号对应检索结果顺序。"
    "如果检索结果与问题无关或检索失败，就根据自身知识正常回答，不要编造引用。"
)


async def weknora_search(query: str, match_count: int = 5) -> str:
    """在知识库中检索与 query 相关的文档片段（带引用编号）。

    DI_ENABLED 时走检索编排器（native/tag_scoped/profile_scoped/profile_augmented），
    否则退回 knowledge-search 全库检索。检索开始/结束通过 ctx["emit"] 推送真实 SSE 事件。"""
    ctx = rag_ctx.get()
    top_k = min(match_count or 5, settings.weknora_top_k)
    emit = (ctx or {}).get("emit")
    if emit:
        emit({"type": "retrieval_started", "query": query})
    tracker = None
    try:
        _t = (ctx or {}).get("tracker")
        if _t:
            tracker = _t
    except Exception:
        pass
    if tracker is None:
        tracker = get_current_tracker()
    tool_obs = tracker.tool_started("weknora_search", {"query": query, "match_count": match_count}) if tracker else None
    with tracing.tool_span("weknora_search", query) as span:
        try:
            from .document_intelligence.config import DI_ENABLED, DI_RETRIEVAL_MODE
            from .document_intelligence.contracts import RetrievalMode
        except ImportError:
            DI_ENABLED = False

        if DI_ENABLED:
            try:
                from .document_intelligence.database import get_session
                from .document_intelligence.retrieval.orchestrator import RetrievalOrchestrator

                s = get_session()
                try:
                    orch = RetrievalOrchestrator(weknora_client)
                    result = await orch.retrieve(s, query,
                                                 requested_mode=RetrievalMode((ctx or {}).get("retrieval_mode") or DI_RETRIEVAL_MODE),
                                                 top_k=top_k)
                    if ctx is not None:
                        ctx["last_result"] = result.model_dump(mode="json")
                    if emit:
                        emit({"type": "retrieval_completed",
                              "mode": result.plan.effective_mode,
                              "status": result.status.value,
                              "candidates": len(result.plan.candidates),
                              "evidences": len(result.evidences)})
                finally:
                    s.close()
                if ctx is not None:
                    for ev in result.evidences:
                        ctx["citations"].append({
                            "source": ev.knowledge_title or "知识库",
                            "content": ev.content[:300],
                            "score": ev.score,
                            "chunk_id": ev.chunk_id,
                            "knowledge_id": ev.knowledge_id,
                        })
                    for i, c in enumerate(ctx["citations"], start=1):
                        c["index"] = i
                    if not result.evidences:
                        ctx["rag_error"] = f"检索无结果（{result.status.value}）"
                        return "（知识库中没有检索到相关内容。请根据你的自身知识回答，不要编造引用。）"
                tracing.update(span, output={
                    "mode": result.plan.effective_mode,
                    "status": result.status.value,
                    "evidences": len(result.evidences),
                    "candidates": len(result.plan.candidates)})
                parts = [f"[{ev.citation_no}] 来源: {ev.knowledge_title}\n{ev.content}"
                         for ev in result.evidences]
                return "\n\n".join(parts)
            except Exception as e:
                logger = __import__("logging").getLogger(__name__)
                logger.warning("DI 检索异常: %s", e)
                if ctx is not None:
                    ctx["rag_error"] = f"DI 检索异常: {e}"
                return f"（知识库检索失败：{e}。请根据你的自身知识回答，不要编造引用。）"

        # 原始路径：仅 DI 未启用时使用
        try:
            hits = await weknora_client.search(
                query, kb_ids=ctx.get("kb_ids") if ctx else None, match_count=top_k
            )
        except WeKnoraError as e:
            tracing.update(span, output=str(e), level="ERROR")
            if tracker and tool_obs is not None:
                tracker.tool_completed(tool_obs, {"error": str(e)[:300]}, status="FAILED")
            if ctx is not None:
                ctx["rag_error"] = str(e)
            return f"（知识库检索失败：{e}。请直接根据你的自身知识回答，不要编造引用。）"

        if ctx is not None:
            for h in hits:
                ctx["citations"].append(
                    {
                        "source": h.knowledge_title,
                        "content": h.content[:300],
                        "score": h.score,
                        "chunk_id": h.chunk_id,
                        "knowledge_id": h.knowledge_id,
                    }
                )
            # 全局统一编号（工具可能多次调用）
            for i, c in enumerate(ctx["citations"], start=1):
                c["index"] = i

        if not hits:
            tracing.update(span, output="无命中结果")
            return "（知识库中没有检索到相关内容。请根据你的自身知识回答，不要编造引用。）"

        parts = [f"[{i}] 来源: {h.knowledge_title}\n{h.content}" for i, h in enumerate(hits, start=1)]
        tracing.update(span, output={"hits": len(hits), "sources": [h.knowledge_title for h in hits]})
        if tracker and tool_obs is not None:
            tracker.tool_completed(tool_obs, {
                "resolved_arguments": {"query": query, "top_k": top_k,
                                       "kb_ids": (ctx or {}).get("kb_ids")},
                "weknora_request": {"api": "POST /knowledge-search",
                                    "knowledge_base_ids": (ctx or {}).get("kb_ids"),
                                    "match_count": top_k},
                "weknora_response": {"hits": [{"title": h.knowledge_title, "score": h.score,
                                               "chunk_id": h.chunk_id,
                                               "content_head": h.content[:500]} for h in hits]},
                "returned_to_model": "\n\n".join(parts),
            })
        return "\n\n".join(parts)


def build_agent(session_id: str, rag: bool) -> Agent:
    tools = [weknora_search] if (rag and RAG_ENABLED) else []
    return Agent(
        name="agno-assistant",
        model=InstrumentedOpenAIChat(
            id=settings.llm_model,
            base_url=settings.llm_base_url,
            api_key=settings.llm_api_key,
        ),
        instructions=[SYSTEM_PROMPT],
        tools=tools,
        db=SqliteDb(db_file=settings.sqlite_path.replace(".db", "_agno.db")),
        session_id=session_id,
        add_history_to_context=True,
        num_history_runs=8,
        markdown=True,
        debug_mode=False,
    )
