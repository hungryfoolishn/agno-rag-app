"""SQLAlchemy 表模型（di_ 前缀，独立数据库 document_intelligence）。"""
import uuid

from sqlalchemy import (JSON, Boolean, DateTime, Float, ForeignKey, Integer,
                        String, Text, UniqueConstraint, Index, func)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

try:
    from pgvector.sqlalchemy import Vector
except ImportError:  # pragma: no cover
    Vector = None


class Base(DeclarativeBase):
    pass


def gen_uuid() -> str:
    return str(uuid.uuid4())


class SyncState(Base):
    __tablename__ = "di_sync_state"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default="singleton")
    last_sync_at: Mapped[str] = mapped_column(String(40), default="")
    stats: Mapped[dict] = mapped_column(JSONB, default=dict)


class DiDocument(Base):
    """WeKnora 文档同步镜像（不含正文）。"""
    __tablename__ = "di_documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    tenant_id: Mapped[str] = mapped_column(String(64), default="default")
    knowledge_base_id: Mapped[str] = mapped_column(String(64), index=True)
    knowledge_id: Mapped[str] = mapped_column(String(64), index=True)
    title: Mapped[str] = mapped_column(Text, default="")
    file_hash: Mapped[str] = mapped_column(String(128), default="")
    source_updated_at: Mapped[str] = mapped_column(String(40), default="")
    source_revision: Mapped[str] = mapped_column(String(160), default="")
    parse_status: Mapped[str] = mapped_column(String(32), default="")
    enable_status: Mapped[str] = mapped_column(String(32), default="enabled")
    file_type: Mapped[str] = mapped_column(String(32), default="")
    last_seen_at: Mapped[str] = mapped_column(String(40), default="")
    missing_since: Mapped[str] = mapped_column(String(40), default="")  # 连续未出现的时间
    __table_args__ = (UniqueConstraint("knowledge_base_id", "knowledge_id", name="uq_di_doc"),)


class DiProfile(Base):
    """当前 Profile（草稿或生效版）。payload 为完整 DocumentProfile JSON。"""
    __tablename__ = "di_profiles"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    document_id: Mapped[str] = mapped_column(ForeignKey("di_documents.id"), unique=True)
    payload: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(32), index=True, default="DRAFT")
    source_status: Mapped[str] = mapped_column(String(32), default="OK")
    category_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    published_version_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    version_no: Mapped[int] = mapped_column(Integer, default=0)  # 已发布版本号
    draft_updated_at: Mapped[str] = mapped_column(String(40), default="")  # 乐观锁
    published_payload: Mapped[dict | None] = mapped_column(JSONB, nullable=True)  # 当前生效版快照
    updated_at: Mapped[str] = mapped_column(String(40), default="")


class DiProfileVersion(Base):
    """版本历史（append-only）。"""
    __tablename__ = "di_profile_versions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    document_id: Mapped[str] = mapped_column(ForeignKey("di_documents.id"), index=True)
    version_no: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(32))  # DRAFT/PUBLISHED/ROLLED_BACK
    change_note: Mapped[str] = mapped_column(Text, default="")
    created_by: Mapped[str] = mapped_column(String(64), default="")
    created_at: Mapped[str] = mapped_column(String(40), default="")
    __table_args__ = (UniqueConstraint("document_id", "version_no", name="uq_di_ver"),)


class DiCategory(Base):
    __tablename__ = "di_categories"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    name: Mapped[str] = mapped_column(String(128))
    parent_id: Mapped[str | None] = mapped_column(String(36), ForeignKey("di_categories.id"), nullable=True)
    path: Mapped[str] = mapped_column(String(512), default="")  # /根/子/孙 缓存
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    description: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (UniqueConstraint("parent_id", "name", name="uq_di_cat"),)


class DiEntity(Base):
    __tablename__ = "di_entities"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    entity_type: Mapped[str] = mapped_column(String(64), default="product")
    standard_name: Mapped[str] = mapped_column(String(256))
    standard_code: Mapped[str] = mapped_column(String(128), default="")
    description: Mapped[str] = mapped_column(Text, default="")
    scope: Mapped[str] = mapped_column(String(8), default="CN")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    updated_at: Mapped[str] = mapped_column(String(40), default="")


class DiEntityAlias(Base):
    __tablename__ = "di_entity_aliases"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    entity_id: Mapped[str] = mapped_column(ForeignKey("di_entities.id", ondelete="CASCADE"), index=True)
    alias: Mapped[str] = mapped_column(String(256))
    alias_norm: Mapped[str] = mapped_column(String(256), index=True)
    __table_args__ = (UniqueConstraint("entity_id", "alias_norm", name="uq_di_alias"),)


class DiKeyword(Base):
    __tablename__ = "di_keywords"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    standard_text: Mapped[str] = mapped_column(String(256))
    aliases: Mapped[list] = mapped_column(JSONB, default=list)  # ["别名1", ...]
    is_core: Mapped[bool] = mapped_column(Boolean, default=False)
    weight: Mapped[float] = mapped_column(Float, default=0.5)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    source: Mapped[str] = mapped_column(String(16), default="MANUAL")
    review_status: Mapped[str] = mapped_column(String(16), default="CONFIRMED")
    created_at: Mapped[str] = mapped_column(String(40), default="")
    __table_args__ = (UniqueConstraint("standard_text", name="uq_di_kw"),)


class DiKeywordDocument(Base):
    __tablename__ = "di_keyword_documents"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    keyword_id: Mapped[str] = mapped_column(ForeignKey("di_keywords.id", ondelete="CASCADE"), index=True)
    document_id: Mapped[str] = mapped_column(ForeignKey("di_documents.id", ondelete="CASCADE"), index=True)
    __table_args__ = (UniqueConstraint("keyword_id", "document_id", name="uq_di_kw_doc"),)


class DiExampleQuestion(Base):
    __tablename__ = "di_example_questions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    document_id: Mapped[str] = mapped_column(ForeignKey("di_documents.id", ondelete="CASCADE"), index=True)
    question: Mapped[str] = mapped_column(Text)
    section_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    source: Mapped[str] = mapped_column(String(16), default="MANUAL")
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)
    review_status: Mapped[str] = mapped_column(String(16), default="PENDING")
    created_at: Mapped[str] = mapped_column(String(40), default="")


class DiAttributeTemplate(Base):
    __tablename__ = "di_attribute_templates"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    name: Mapped[str] = mapped_column(String(128), unique=True)
    created_at: Mapped[str] = mapped_column(String(40), default="")


class DiAttributeDefinition(Base):
    __tablename__ = "di_attribute_definitions"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    template_id: Mapped[str] = mapped_column(ForeignKey("di_attribute_templates.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(64))
    name: Mapped[str] = mapped_column(String(128))
    value_type: Mapped[str] = mapped_column(String(16))
    enum_options: Mapped[list] = mapped_column(JSONB, default=list)
    required: Mapped[bool] = mapped_column(Boolean, default=False)
    searchable: Mapped[bool] = mapped_column(Boolean, default=True)
    filterable: Mapped[bool] = mapped_column(Boolean, default=False)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    __table_args__ = (UniqueConstraint("template_id", "code", name="uq_di_attrdef"),)


class DiDocumentAttribute(Base):
    __tablename__ = "di_document_attributes"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    document_id: Mapped[str] = mapped_column(ForeignKey("di_documents.id", ondelete="CASCADE"), index=True)
    code: Mapped[str] = mapped_column(String(64))
    value: Mapped[str] = mapped_column(Text, default="")
    __table_args__ = (UniqueConstraint("document_id", "code", name="uq_di_docattr"),)


class DiSection(Base):
    __tablename__ = "di_sections"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    document_id: Mapped[str] = mapped_column(ForeignKey("di_documents.id", ondelete="CASCADE"), index=True)
    parent_section_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    title: Mapped[str] = mapped_column(Text, default="")
    heading_level: Mapped[int] = mapped_column(Integer, default=1)
    section_path: Mapped[str] = mapped_column(String(512), default="")
    source_anchor: Mapped[str] = mapped_column(String(64), default="")  # chunk_id
    content_head: Mapped[str] = mapped_column(Text, default="")
    source_revision: Mapped[str] = mapped_column(String(160), default="")
    sort_no: Mapped[int] = mapped_column(Integer, default=0)


class DiScopeConfig(Base):
    __tablename__ = "di_doc_scope_configs"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    name: Mapped[str] = mapped_column(String(128))
    cn_en: Mapped[str] = mapped_column(String(8), default="CN")
    kb_ids: Mapped[list] = mapped_column(JSONB, default=list)
    document_ids: Mapped[list | None] = mapped_column(JSONB, nullable=True)  # None=全部
    tag_ids: Mapped[list | None] = mapped_column(JSONB, nullable=True)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True)


class DiScopeIndex(Base):
    """语义索引（摘要/典型问题向量化）。embedding 维度动态，不写死。"""
    __tablename__ = "di_scope_index"
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=gen_uuid)
    kind: Mapped[str] = mapped_column(String(32), index=True)  # summary | question
    ref_id: Mapped[str] = mapped_column(String(36), index=True)  # document_id / question_id
    document_id: Mapped[str] = mapped_column(String(36), index=True)
    if Vector:
        embedding: Mapped[list | None] = mapped_column(Vector(), nullable=True)
    else:  # pragma: no cover
        embedding: Mapped[list | None] = mapped_column(Text, nullable=True)
    text_used: Mapped[str] = mapped_column(Text, default="")
    source_revision: Mapped[str] = mapped_column(String(160), default="")
    status: Mapped[str] = mapped_column(String(16), default="PENDING")
    updated_at: Mapped[str] = mapped_column(String(40), default="")


ALL_TABLES = [SyncState, DiDocument, DiProfile, DiProfileVersion, DiCategory,
              DiEntity, DiEntityAlias, DiKeyword, DiKeywordDocument,
              DiExampleQuestion, DiAttributeTemplate, DiAttributeDefinition,
              DiDocumentAttribute, DiSection, DiScopeConfig, DiScopeIndex]
