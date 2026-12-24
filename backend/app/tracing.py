"""Langfuse v5（OTel 风格）追踪：任何失败都静默降级，绝不阻塞对话主流程。"""
import logging
from contextlib import nullcontext

logger = logging.getLogger(__name__)

from .config import settings, TRACE_ENABLED

_lf = None


def get_lf():
    """返回 Langfuse 单例；未启用或初始化失败返回 None。"""
    global _lf
    if not TRACE_ENABLED:
        return None
    if _lf is None:
        try:
            from langfuse import get_client

            _lf = get_client()
        except Exception as e:
            logger.warning("Langfuse 初始化失败，追踪已禁用: %s", e)
            return None
    return _lf


def _cm(coro_cm, name):
    try:
        return coro_cm
    except Exception as e:
        logger.warning("Langfuse %s 创建失败: %s", name, e)
        return nullcontext(None)


def root_span(name: str, trace_input=None, session_id: str | None = None):
    """顶层 trace span；返回 context manager（yield LangfuseSpan 或 None）。"""
    lf = get_lf()
    if lf is None:
        return nullcontext(None)
    try:
        from langfuse.types import TraceContext

        return lf.start_as_current_observation(
            name=name,
            as_type="span",
            input=trace_input,
            trace_context=TraceContext(session_id=session_id),
        )
    except Exception:
        # TraceContext 兼容性兜底：不带 session_id 再试
        try:
            return lf.start_as_current_observation(name=name, as_type="span", input=trace_input)
        except Exception as e:
            logger.warning("Langfuse root_span 失败: %s", e)
            return nullcontext(None)


def generation(name: str, model: str, trace_input=None):
    lf = get_lf()
    if lf is None:
        return nullcontext(None)
    try:
        return lf.start_as_current_observation(
            name=name, as_type="generation", model=model, input=trace_input
        )
    except Exception as e:
        logger.warning("Langfuse generation 失败: %s", e)
        return nullcontext(None)


def agent_span(name: str, trace_input=None):
    """AGENT_RUN 父 span（真实模型 Generation 由 OpenAI drop-in 独立记录）。"""
    lf = get_lf()
    if lf is None:
        from contextlib import nullcontext
        return nullcontext(None)
    try:
        return lf.start_as_current_observation(name=name, as_type="span", input=trace_input)
    except Exception as e:
        logger.warning("Langfuse agent_span 失败: %s", e)
        from contextlib import nullcontext
        return nullcontext(None)


def tool_span(name: str, trace_input=None):
    lf = get_lf()
    if lf is None:
        return nullcontext(None)
    try:
        return lf.start_as_current_observation(name=name, as_type="tool", input=trace_input)
    except Exception as e:
        logger.warning("Langfuse tool_span 失败: %s", e)
        return nullcontext(None)


def update(obs, output=None, usage=None, level: str | None = None):
    """更新观测对象输出；obs 为 None 时静默跳过。"""
    if obs is None:
        return
    try:
        kw = {}
        if output is not None:
            kw["output"] = output
        if usage:
            kw["usage_details"] = usage
        if level:
            kw["level"] = level
        obs.update(**kw)
    except Exception as e:
        logger.warning("Langfuse update 失败: %s", e)


def set_session_id(session_id: str):
    """在当前 trace 上挂 session id（OTel attribute：session.id）。"""
    if not TRACE_ENABLED:
        return
    try:
        from opentelemetry import trace as otel_trace

        otel_trace.get_current_span().set_attribute("session.id", session_id)
    except Exception as e:
        logger.warning("设置 trace session_id 失败: %s", e)


def current_trace_url() -> str | None:
    lf = get_lf()
    if lf is None:
        return None
    try:
        url = lf.get_trace_url()
    except Exception as e:
        logger.warning("获取 trace url 失败: %s", e)
        return None
    if url and settings.langfuse_host in url:
        url = url.replace(settings.langfuse_host, settings.langfuse_public_host)
    return url


def flush():
    lf = get_lf()
    if lf is None:
        return
    try:
        lf.flush()
    except Exception as e:
        logger.warning("Langfuse flush 失败: %s", e)
