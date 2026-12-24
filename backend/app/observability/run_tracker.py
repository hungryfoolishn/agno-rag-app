"""Run Tracker：单次 Agent Run 的执行观测状态（contextvar，跨 SSE/Tool/模型调用共享）。

- SSE 事件实时经 emit 回调推送（真实事件，非模拟顺序）
- Langfuse Generation 由 OpenAI drop-in 自动记录（权威持久化）
- 本 tracker 维护轻量节点列表用于 Run Snapshot 与 Inspector 实时树
"""
import contextvars
import time
import uuid
from dataclasses import dataclass, field


def _now() -> float:
    return time.time()


@dataclass
class Observation:
    observation_id: str
    type: str          # AGENT_RUN / GENERATION / TOOL / RETRIEVAL / EMBEDDING / WEKNORA_SEARCH / ERROR
    name: str
    parent_observation_id: str | None = None
    status: str = "RUNNING"   # RUNNING/COMPLETED/FAILED/CANCELLED
    started_at: float = 0.0
    duration_ms: float | None = None
    input: dict | None = None
    output: dict | None = None
    usage: dict | None = None
    sequence: int = 0

    def to_dict(self) -> dict:
        d = {
            "observation_id": self.observation_id,
            "type": self.type,
            "name": self.name,
            "parent_observation_id": self.parent_observation_id,
            "sequence": self.sequence,
            "status": self.status,
            "started_at": self.started_at,
            "duration_ms": self.duration_ms,
            "input": self.input,
            "output": self.output,
            "usage": self.usage,
        }
        return d


@dataclass
class RunTracker:
    session_id: str
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex[:16])
    emit: object = None
    observations: list = field(default_factory=list)
    seq: int = 0
    model_calls: int = 0
    tool_calls: int = 0
    retrieval_calls: int = 0
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    first_token_at: float | None = None
    started_at: float = field(default_factory=_now)

    def emit_event(self, ev: dict):
        if self.emit:
            try:
                self.emit(dict(ev))
            except Exception:
                pass

    def _next_seq(self) -> int:
        self.seq += 1
        return self.seq

    def start_observation(self, type_: str, name: str, parent: str | None = None,
                          input_data: dict | None = None, obs_id: str | None = None) -> Observation:
        obs = Observation(
            observation_id=obs_id or uuid.uuid4().hex[:12],
            type=type_, name=name, parent_observation_id=parent,
            status="RUNNING", started_at=_now(), input=input_data,
            sequence=self._next_seq(),
        )
        self.observations.append(obs)
        self.emit_event({"type": f"{type_.lower()}_started", "observation": obs.to_dict(),
                         "run_id": self.run_id})
        return obs

    def end_observation(self, obs: Observation, output: dict | None = None,
                        status: str = "COMPLETED", usage: dict | None = None):
        obs.status = status
        obs.duration_ms = int((_now() - obs.started_at) * 1000)
        if output is not None:
            obs.output = output
        if usage:
            obs.usage = usage
        self.emit_event({"type": f"{obs.type.lower()}_completed", "observation": obs.to_dict(),
                         "run_id": self.run_id})

    def model_started(self, kwargs: dict) -> tuple[str, Observation]:
        self.model_calls += 1
        messages = kwargs.get("messages") or []
        tools = kwargs.get("tools") or []
        inp = {
            "model": kwargs.get("model"),
            "stream": kwargs.get("stream", False),
            "message_count": len(messages),
            "messages": [
                {"role": m.get("role"), "content": (m.get("content") or "")[:2000],
                 "tool_call_id": m.get("tool_call_id"),
                 "tool_calls": m.get("tool_calls")}
                for m in messages
            ],
            "tool_definitions": tools,
            "request_params": {k: v for k, v in kwargs.items()
                               if k not in ("messages", "tools", "stream") and v is not None},
        }
        obs = self.start_observation("GENERATION", f"LLM Call {self.model_calls}",
                                     parent="agno-agent", input_data=inp)
        return obs.observation_id, obs

    def model_completed(self, obs: Observation, response_summary: dict):
        self.end_observation(obs, output=response_summary,
                             usage=response_summary.get("usage"))

    def tool_started(self, name: str, args: dict, parent: str | None = "agno-agent") -> Observation:
        self.tool_calls += 1
        return self.start_observation("TOOL", name, parent=parent,
                                      input_data={"model_arguments": args})

    def tool_completed(self, obs: Observation, layers: dict):
        self.end_observation(obs, output=layers)

    def record_first_token(self):
        if self.first_token_at is None:
            self.first_token_at = _now()

    def summary(self) -> dict:
        return {
            "run_id": self.run_id,
            "model_call_count": self.model_calls,
            "tool_call_count": self.tool_calls,
            "retrieval_call_count": self.retrieval_calls,
            "first_token_ms": int((self.first_token_at - self.started_at) * 1000) if self.first_token_at else None,
            "observations": [o.to_dict() for o in self.observations],
        }


_current_tracker: contextvars.ContextVar = contextvars.ContextVar("run_tracker", default=None)


def set_tracker(tracker: RunTracker):
    return _current_tracker.set(tracker)


def get_current_tracker() -> RunTracker | None:
    return _current_tracker.get()


def reset_tracker(token):
    _current_tracker.reset(token)
