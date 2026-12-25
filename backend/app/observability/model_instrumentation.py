"""真实模型调用插桩：Langfuse OpenAI drop-in + Run Tracker SSE 事件。

策略（Phase 0 审计结论）：
- 子类化 agno OpenAIChat，get_async_client/get_client 返回 langfuse 官方 drop-in 客户端
  （每次真实 completions.create 自动记录为独立 Generation，含完整 messages/tools/usage），
  不修改 site-packages，无全局 monkey patch。
- 在返回的实例上包装 chat.completions.create（实例级），
  发射 model_started/model_completed SSE 事件并写入 Run Tracker。
- 流式：create 返回 Stream 对象时即记 completed（provider 握手完成），
  usage 由 Langfuse wrapper 在流耗尽后随 Generation 上报（前端由 Langfuse 合并补齐）。
"""
import logging
import time

from agno.models.openai import OpenAIChat

from .run_tracker import get_current_tracker

def _get_tracker():
    """优先从 rag_ctx（已跨 agno 任务传播）取 tracker，兜底 contextvar。"""
    try:
        from ..agent import rag_ctx
        ctx = rag_ctx.get()
        if ctx and ctx.get("tracker"):
            return ctx["tracker"]
    except Exception:
        pass
    return get_current_tracker()

logger = logging.getLogger(__name__)


def _summarize_response(response) -> dict:
    """从 OpenAI 响应对象提取真实摘要（支持流式和非流式）。"""
    out = {"provider": "openai-compatible"}
    if hasattr(response, '__aiter__') or 'Stream' in type(response).__name__:
        out["streaming"] = True
        return out
    try:
        choice = response.choices[0]
        out["finish_reason"] = getattr(choice, "finish_reason", None)
        msg = getattr(choice, "message", None)
        if msg is not None:
            content = getattr(msg, "content", None)
            out["content_length"] = len(content) if content else 0
            tool_calls = getattr(msg, "tool_calls", None)
            if tool_calls:
                out["tool_calls"] = [
                    {"id": tc.id, "name": tc.function.name,
                     "arguments": tc.function.arguments}
                    for tc in tool_calls
                ]
        usage = getattr(response, "usage", None)
        if usage is not None:
            out["usage"] = {
                "input": getattr(usage, "prompt_tokens", None),
                "output": getattr(usage, "completion_tokens", None),
                "total": getattr(usage, "total_tokens", None),
            }
        out["response_id"] = getattr(response, "id", None)
    except Exception as e:
        out["summarize_error"] = str(e)[:120]
    return out


def _instrument(client, is_async: bool):
    """实例级包装 chat.completions.create：SSE 事件 + Tracker 记录。"""
    original = client.chat.completions.create

    if is_async:
        async def instrumented_create(*args, **kwargs):
            tracker = _get_tracker()
            obs = None
            if tracker:
                obs_id, obs = tracker.model_started(kwargs)
            t0 = time.time()
            try:
                response = await original(*args, **kwargs)
                if tracker and obs is not None:
                    if kwargs.get("stream") and hasattr(response, '__aiter__'):
                        return _wrap_stream(response, obs, tracker, t0)
                    summary = _summarize_response(response)
                    summary["handshake_ms"] = int((time.time() - t0) * 1000)
                    tracker.model_completed(obs, summary)
                return response
            except Exception as e:
                if tracker and obs is not None:
                    tracker.end_observation(obs, output={"error": str(e)[:300]}, status="FAILED")
                raise
        client.chat.completions.create = instrumented_create
    else:
        def instrumented_create(*args, **kwargs):
            tracker = _get_tracker()
            obs = None
            if tracker:
                _, obs = tracker.model_started(kwargs)
            try:
                response = original(*args, **kwargs)
                if tracker and obs is not None:
                    tracker.model_completed(obs, _summarize_response(response))
                return response
            except Exception as e:
                if tracker and obs is not None:
                    tracker.end_observation(obs, output={"error": str(e)[:300]}, status="FAILED")
                raise
        client.chat.completions.create = instrumented_create
    return client


class InstrumentedOpenAIChat(OpenAIChat):
    """agno OpenAIChat 子类：Langfuse drop-in 客户端 + Tracker 事件。"""

    def get_client(self):
        from langfuse.openai import OpenAI as LFOpenAI

        if self.client is not None and not self.client.is_closed():
            return self.client
        from openai import OpenAI as OpenAIClient
        # drop-in 兼容同样的构造参数
        client = LFOpenAI(**self._get_client_params())
        self.client = _instrument(client, is_async=False)
        return self.client

    def get_async_client(self):
        from langfuse.openai import AsyncOpenAI as LFAsyncOpenAI

        if self.async_client is not None and not self.async_client.is_closed():
            return self.async_client
        client = LFAsyncOpenAI(**self._get_client_params())
        self.async_client = _instrument(client, is_async=True)
        return self.async_client


async def _wrap_stream(stream, obs, tracker, t0):
    """包装 AsyncStream，消费中收集 tool_calls 和 usage，流耗尽后更新 observation。"""
    collected_text = []
    collected_tool_calls = {}
    finish_reason = None
    usage = None
    first_chunk_time = None
    async for chunk in stream:
        if first_chunk_time is None:
            first_chunk_time = time.time()
            tracker.record_first_token()
        try:
            if chunk.choices:
                delta = chunk.choices[0].delta
                if delta and delta.content:
                    collected_text.append(delta.content)
                if delta and delta.tool_calls:
                    for tc in delta.tool_calls:
                        idx = tc.index if hasattr(tc, 'index') else 0
                        if idx not in collected_tool_calls:
                            collected_tool_calls[idx] = {"id": "", "name": "", "arguments": ""}
                        if hasattr(tc, 'id') and tc.id:
                            collected_tool_calls[idx]["id"] = tc.id
                        fn = getattr(tc, 'function', None)
                        if fn:
                            if fn.name:
                                collected_tool_calls[idx]["name"] = fn.name
                            if fn.arguments:
                                collected_tool_calls[idx]["arguments"] += fn.arguments
                if chunk.choices[0].finish_reason:
                    finish_reason = chunk.choices[0].finish_reason
            if hasattr(chunk, 'usage') and chunk.usage:
                usage = {"input": getattr(chunk.usage, "prompt_tokens", None),
                         "output": getattr(chunk.usage, "completion_tokens", None),
                         "total": getattr(chunk.usage, "total_tokens", None)}
        except Exception:
            pass
        yield chunk
    tool_calls_list = [v for k, v in sorted(collected_tool_calls.items())]
    summary = {
        "provider": "openai-compatible", "streaming": True,
        "handshake_ms": int((time.time() - t0) * 1000),
        "first_chunk_ms": int((first_chunk_time - t0) * 1000) if first_chunk_time else None,
        "content_length": sum(len(t) for t in collected_text),
        "content_preview": "".join(collected_text)[:500],
        "finish_reason": finish_reason, "usage": usage,
    }
    if tool_calls_list:
        summary["tool_calls"] = tool_calls_list
    tracker.end_observation(obs, output=summary, usage=usage)
