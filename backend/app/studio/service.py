"""Studio 服务层：Run 快照、Issues 状态机、验证记录、上下文关联。"""
import json
import logging
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import Issue, IssueActivity, IssueValidation, RunSnapshot

logger = logging.getLogger(__name__)

ALLOWED_TRANSITIONS = {
    "OPEN": {"ANALYZING", "IN_PROGRESS", "CLOSED"},
    "ANALYZING": {"IN_PROGRESS", "PENDING_VALIDATION"},
    "IN_PROGRESS": {"PENDING_VALIDATION"},
    "PENDING_VALIDATION": {"RESOLVED", "IN_PROGRESS"},
    "RESOLVED": {"CLOSED"},
    "CLOSED": {"REOPENED"},
    "REOPENED": {"ANALYZING", "IN_PROGRESS"},
}

ISSUE_TYPES = [
    "ENTITY_MISS", "ALIAS_MISS", "KEYWORD_MISS", "TAG_FAILURE", "DOCUMENT_MISS",
    "CHUNK_MISS", "RANKING_FAILURE", "KNOWLEDGE_GAP", "OUTDATED_KNOWLEDGE",
    "WRONG_PRODUCT", "WRONG_EVIDENCE", "AMBIGUOUS_QUERY", "TOOL_FAILURE",
    "MODEL_FAILURE", "ANSWER_GROUNDING_FAILURE", "SLOW_RESPONSE", "OTHER",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def next_case_no(s: Session) -> str:
    n = s.execute(select(func.count()).select_from(Issue)).scalar() or 0
    return f"CASE-{n + 1:04d}"


def save_run_snapshot(s: Session, data: dict) -> str:
    row = RunSnapshot(
        session_id=data.get("session_id") or "",
        user_message_id=data.get("user_message_id"),
        assistant_message_id=data.get("assistant_message_id"),
        trace_url=data.get("trace_url") or "",
        trace_id=data.get("trace_id") or "",
        status=data.get("status") or "completed",
        original_query=data.get("original_query") or "",
        retrieval_mode=data.get("requested_mode") or "",
        effective_mode=data.get("effective_mode") or "",
        scope_kb_ids=data.get("scope_kb_ids") or [],
        candidates=data.get("candidates") or [],
        evidences=data.get("evidences") or [],
        citations=data.get("citations") or [],
        diagnostics=data.get("diagnostics") or {},
        elapsed_ms=data.get("elapsed_ms") or {},
        answer_text=(data.get("answer_text") or "")[:8000],
        fallback_reason=data.get("fallback_reason"),
        error_category=data.get("error_category"),
        observations=data.get("observations") or [],
        first_token_ms=data.get("first_token_ms"),
        model_call_count=data.get("model_call_count") or 0,
        tool_call_count=data.get("tool_call_count") or 0,
        created_at=_now(),
    )
    s.add(row)
    s.commit()
    return row.id


def get_run(s: Session, run_id: str) -> dict | None:
    row = s.get(RunSnapshot, run_id)
    if row is None:
        return None
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}


def list_runs(s: Session, session_id: str | None = None, limit: int = 50) -> list[dict]:
    q = select(RunSnapshot).order_by(RunSnapshot.created_at.desc()).limit(min(limit, 200))
    if session_id:
        q = q.where(RunSnapshot.session_id == session_id)
    return [{c.name: getattr(r, c.name) for c in r.__table__.columns} for r in s.execute(q).scalars().all()]


def create_issue(s: Session, data: dict) -> dict:
    now = _now()
    row = Issue(
        case_no=next_case_no(s),
        title=(data.get("title") or data.get("original_question") or "未命名问题")[:200],
        description=data.get("description") or "",
        issue_type=data.get("issue_type") or "OTHER",
        secondary_type=data.get("secondary_type"),
        priority=data.get("priority") or "P2",
        status="OPEN",
        source=data.get("source") or "manual",
        kb_id=data.get("kb_id"),
        run_id=data.get("run_id"),
        session_id=data.get("session_id"),
        message_id=data.get("message_id"),
        trace_id=data.get("trace_id"),
        original_question=data.get("original_question") or "",
        original_answer=(data.get("original_answer") or "")[:8000],
        expected_answer=data.get("expected_answer") or "",
        expected_document_ids=data.get("expected_document_ids") or [],
        created_at=now,
        updated_at=now,
    )
    s.add(row)
    s.flush()
    s.add(IssueActivity(issue_id=row.id, kind="created", actor=data.get("actor", "user"),
                        content=f"创建问题（来源 {row.source}）",
                        data={"run_id": row.run_id, "trace_id": row.trace_id}, created_at=now))
    s.commit()
    return {"id": row.id, "case_no": row.case_no, "status": row.status}


def get_issue(s: Session, issue_id: str) -> dict | None:
    row = s.get(Issue, issue_id)
    if row is None:
        return None
    d = {c.name: getattr(row, c.name) for c in row.__table__.columns}
    acts = s.execute(select(IssueActivity).where(IssueActivity.issue_id == issue_id)
                     .order_by(IssueActivity.created_at)).scalars().all()
    d["activities"] = [{c.name: getattr(a, c.name) for c in a.__table__.columns} for a in acts]
    vals = s.execute(select(IssueValidation).where(IssueValidation.issue_id == issue_id)
                     .order_by(IssueValidation.created_at)).scalars().all()
    d["validations"] = [{c.name: getattr(v, c.name) for c in v.__table__.columns} for v in vals]
    if row.run_id:
        run = get_run(s, row.run_id)
        if run:
            d["run"] = run
    return d


def list_issues(s: Session, status: str | None = None, issue_type: str | None = None,
                q: str | None = None, limit: int = 100) -> list[dict]:
    qy = select(Issue).order_by(Issue.updated_at.desc()).limit(min(limit, 200))
    if status:
        qy = qy.where(Issue.status == status)
    if issue_type:
        qy = qy.where(Issue.issue_type == issue_type)
    if q:
        qy = qy.where(Issue.title.contains(q) | Issue.original_question.contains(q) |
                      Issue.case_no.contains(q))
    return [{c.name: getattr(r, c.name) for c in r.__table__.columns}
            for r in s.execute(qy).scalars().all()]


def update_issue(s: Session, issue_id: str, patch: dict, actor: str = "user") -> dict:
    row = s.get(Issue, issue_id)
    if row is None:
        raise LookupError("问题不存在")
    now = _now()
    new_status = patch.get("status")
    if new_status and new_status != row.status:
        allowed = ALLOWED_TRANSITIONS.get(row.status, set())
        if new_status not in allowed:
            raise ValueError(f"不允许的状态转换 {row.status} → {new_status}（允许: {sorted(allowed)}）")
        row.status = new_status
        if new_status == "RESOLVED":
            # 知识修复类问题需要至少一条验证记录才能标记解决
            has_validation = s.execute(select(func.count()).select_from(IssueValidation)
                                       .where(IssueValidation.issue_id == issue_id)).scalar()
            if not has_validation:
                raise ValueError("缺少验证记录：请先执行原问题验证（草稿预览或发布后）再标记解决")
            row.resolved_at = now
        s.add(IssueActivity(issue_id=issue_id, kind="status", actor=actor,
                            content=f"{row.status} → {new_status}", created_at=now))
    if patch.get("assignee") is not None:
        row.assignee = patch["assignee"]
        s.add(IssueActivity(issue_id=issue_id, kind="assignee", actor=actor,
                            content=f"负责人设为 {patch['assignee'] or '(空)'}", created_at=now))
    if patch.get("priority") is not None:
        row.priority = patch["priority"]
    if patch.get("issue_type") is not None:
        row.issue_type = patch["issue_type"]
    if patch.get("resolution_summary") is not None:
        row.resolution_summary = patch["resolution_summary"]
    if patch.get("comment"):
        s.add(IssueActivity(issue_id=issue_id, kind="comment", actor=actor,
                            content=patch["comment"], created_at=now))
    if patch.get("knowledge_ref"):
        s.add(IssueActivity(issue_id=issue_id, kind="knowledge", actor=actor,
                            content=patch["knowledge_ref"], created_at=now))
    if patch.get("regression_added") is True:
        row.regression_added = True
        s.add(IssueActivity(issue_id=issue_id, kind="regression", actor=actor,
                            content="加入回归评测集", created_at=now))
    row.updated_at = now
    s.commit()
    return {"id": row.id, "status": row.status, "case_no": row.case_no}


def add_validation(s: Session, issue_id: str, stage: str, query: str,
                   result: dict, hit_expected: bool | None, note: str = "") -> dict:
    if s.get(Issue, issue_id) is None:
        raise LookupError("问题不存在")
    row = IssueValidation(issue_id=issue_id, stage=stage, query=query,
                          result=result, hit_expected=hit_expected, note=note, created_at=_now())
    s.add(row)
    s.add(IssueActivity(issue_id=issue_id, kind="validate", actor="user",
                        content=f"验证记录[{stage}]：期望命中={hit_expected}", created_at=_now()))
    s.commit()
    return {"id": row.id, "stage": row.stage}


def run_context_for_message(s: Session, session_id: str, assistant_message_id: int) -> dict | None:
    """消息 → run 快照（按时间取该消息之前最近的一条，或匹配 assistant_message_id）。"""
    row = s.execute(select(RunSnapshot).where(
        RunSnapshot.session_id == session_id,
        RunSnapshot.assistant_message_id == assistant_message_id)).scalars().first()
    if row is None:
        row = s.execute(select(RunSnapshot).where(
            RunSnapshot.session_id == session_id).order_by(RunSnapshot.created_at.desc())).scalars().first()
    if row is None:
        return None
    return {c.name: getattr(row, c.name) for c in row.__table__.columns}
