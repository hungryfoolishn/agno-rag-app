"""UR Studio V2 数据模型（di_ 业务库内新增表，幂等建表）。"""
from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from ..document_intelligence.models import Base  # 同库同 metadata
from ..document_intelligence.models import gen_uuid

# 注意：本模块 import 自 document_intelligence.database，同库同 metadata


class RunSnapshot(Base):
    """不可变执行快照：一次 Agent Run 的完整事实（9.3）。"""
    __tablename__ = "studio_runs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    session_id: Mapped[str] = mapped_column(String(64), index=True)
    user_message_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    assistant_message_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    trace_url: Mapped[str] = mapped_column(String(512), default="")
    trace_id: Mapped[str] = mapped_column(String(64), default="", index=True)
    status: Mapped[str] = mapped_column(String(24), default="completed")  # completed/error/stopped
    original_query: Mapped[str] = mapped_column(Text, default="")
    retrieval_mode: Mapped[str] = mapped_column(String(32), default="")
    effective_mode: Mapped[str] = mapped_column(String(32), default="")
    scope_kb_ids: Mapped[list] = mapped_column(JSON, default=list)
    candidates: Mapped[list] = mapped_column(JSON, default=list)      # [{title,rank,score,reasons,channel_ranks}]
    evidences: Mapped[list] = mapped_column(JSON, default=list)       # [{chunk_id,knowledge_id,knowledge_title,content_head,score,citation_no}]
    citations: Mapped[list] = mapped_column(JSON, default=list)       # 展示用引用
    diagnostics: Mapped[dict] = mapped_column(JSON, default=dict)
    elapsed_ms: Mapped[dict] = mapped_column(JSON, default=dict)
    answer_text: Mapped[str] = mapped_column(Text, default="")
    fallback_reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    error_category: Mapped[str | None] = mapped_column(String(64), nullable=True)
    observations: Mapped[list] = mapped_column(JSON, default=list)  # 统一观测契约节点
    first_token_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    model_call_count: Mapped[int] = mapped_column(Integer, default=0)
    tool_call_count: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[str] = mapped_column(String(40), default="")


class Issue(Base):
    """Bad Case 问题主表。"""
    __tablename__ = "studio_issues"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    case_no: Mapped[str] = mapped_column(String(24), unique=True)  # CASE-0001
    title: Mapped[str] = mapped_column(String(256))
    description: Mapped[str] = mapped_column(Text, default="")
    issue_type: Mapped[str] = mapped_column(String(48), default="OTHER")
    secondary_type: Mapped[str | None] = mapped_column(String(48), nullable=True)
    priority: Mapped[str] = mapped_column(String(16), default="P2")  # P0-P3
    status: Mapped[str] = mapped_column(String(24), default="OPEN", index=True)
    source: Mapped[str] = mapped_column(String(24), default="chat")  # chat/lab/trace/manual
    assignee: Mapped[str | None] = mapped_column(String(64), nullable=True)
    kb_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    # 关联上下文（不可变事实引用）
    run_id: Mapped[str | None] = mapped_column(String(36), nullable=True, index=True)
    session_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    message_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    trace_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    original_question: Mapped[str] = mapped_column(Text, default="")
    original_answer: Mapped[str] = mapped_column(Text, default="")
    expected_answer: Mapped[str] = mapped_column(Text, default="")
    expected_document_ids: Mapped[list] = mapped_column(JSON, default=list)
    resolution_summary: Mapped[str] = mapped_column(Text, default="")
    regression_added: Mapped[bool] = mapped_column(Boolean, default=False)
    created_at: Mapped[str] = mapped_column(String(40), default="")
    updated_at: Mapped[str] = mapped_column(String(40), default="")
    resolved_at: Mapped[str | None] = mapped_column(String(40), nullable=True)


class IssueActivity(Base):
    """问题活动日志（状态变更/评论/知识修改引用）。"""
    __tablename__ = "studio_issue_activities"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    issue_id: Mapped[str] = mapped_column(String(36), ForeignKey("studio_issues.id", ondelete="CASCADE"), index=True)
    kind: Mapped[str] = mapped_column(String(24))  # created/status/comment/knowledge/validate/close/reopen
    actor: Mapped[str] = mapped_column(String(64), default="user")
    content: Mapped[str] = mapped_column(Text, default="")
    data: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[str] = mapped_column(String(40), default="")


class IssueValidation(Base):
    """验证记录：修改前/草稿预览/发布后/最新回答 的真实检索结果。"""
    __tablename__ = "studio_issue_validations"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    issue_id: Mapped[str] = mapped_column(String(36), ForeignKey("studio_issues.id", ondelete="CASCADE"), index=True)
    stage: Mapped[str] = mapped_column(String(24))  # before / draft_preview / published / latest
    query: Mapped[str] = mapped_column(Text, default="")
    result: Mapped[dict] = mapped_column(JSON, default=dict)  # top titles + candidates
    hit_expected: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    note: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[str] = mapped_column(String(40), default="")


STUDIO_TABLES = [RunSnapshot, Issue, IssueActivity, IssueValidation]
