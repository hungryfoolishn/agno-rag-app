"""Document Intelligence 统一契约（Pydantic v2）。见 docs/document-intelligence-v1/04-data-contract.md"""
from __future__ import annotations

import enum
from typing import Any, Literal

from pydantic import BaseModel, Field


class ProfileStatus(str, enum.Enum):
    DRAFT = "DRAFT"
    PUBLISHED = "PUBLISHED"
    REVIEW_REQUIRED = "REVIEW_REQUIRED"
    DISABLED = "DISABLED"
    ARCHIVED = "ARCHIVED"


class SourceStatus(str, enum.Enum):
    OK = "OK"
    SOURCE_CHANGED = "SOURCE_CHANGED"
    DELETED = "DELETED"


class IndexState(str, enum.Enum):
    PENDING = "PENDING"
    BUILDING = "BUILDING"
    READY = "READY"
    FAILED = "FAILED"
    STALE = "STALE"


class ScopeType(str, enum.Enum):
    UNCONFIGURED = "UNCONFIGURED"
    EXPLICIT_ALL_AUTHORIZED = "EXPLICIT_ALL_AUTHORIZED"
    AUTHORIZED_SUBSET = "AUTHORIZED_SUBSET"
    EMPTY_SCOPE = "EMPTY_SCOPE"
    INVALID_SCOPE = "INVALID_SCOPE"


class ValueType(str, enum.Enum):
    TEXT = "TEXT"
    NUMBER = "NUMBER"
    ENUM = "ENUM"
    MULTI_SELECT = "MULTI_SELECT"
    DATE = "DATE"
    BOOLEAN = "BOOLEAN"
    ENTITY = "ENTITY"


class RetrievalMode(str, enum.Enum):
    NATIVE = "native"
    TAG_SCOPED = "tag_scoped"
    PROFILE_SCOPED = "profile_scoped"
    PROFILE_AUGMENTED = "profile_augmented"


class RetrievalStatus(str, enum.Enum):
    SUCCESS = "SUCCESS"
    NO_DOCUMENT_MATCH = "NO_DOCUMENT_MATCH"
    NO_CONTENT_MATCH = "NO_CONTENT_MATCH"
    AMBIGUOUS = "AMBIGUOUS"
    NEED_CLARIFICATION = "NEED_CLARIFICATION"
    SCOPE_DENIED = "SCOPE_DENIED"
    INDEX_NOT_READY = "INDEX_NOT_READY"
    SOURCE_CHANGED = "SOURCE_CHANGED"
    RETRIEVAL_ERROR = "RETRIEVAL_ERROR"


class KnowledgeIdentity(BaseModel):
    tenant_id: str = "default"
    knowledge_base_id: str
    knowledge_id: str
    source_revision: str = ""


class DocumentSource(BaseModel):
    knowledge_base_id: str
    knowledge_id: str
    title: str
    file_hash: str = ""
    updated_at: str = ""
    parse_status: str = ""
    enable_status: str = ""
    file_type: str = ""
    source_revision: str = ""


class ProfileKeyword(BaseModel):
    text: str
    weight: float = 0.5
    is_core: bool = False
    source: Literal["MANUAL", "AI"] = "MANUAL"
    review_status: Literal["PENDING", "CONFIRMED"] = "CONFIRMED"


class ProfileEntity(BaseModel):
    name: str
    aliases: list[str] = []
    entity_id: str | None = None  # 关联全局实体库


class DocumentProfile(BaseModel):
    document_id: str
    identity: KnowledgeIdentity
    title: str
    category_id: str | None = None
    document_type: str = ""
    tags: list[str] = []
    entities: list[ProfileEntity] = []
    keywords: list[ProfileKeyword] = []
    summary: str = ""
    example_question_ids: list[str] = []
    attributes: dict[str, Any] = {}
    attribute_template_id: str | None = None
    status: ProfileStatus = ProfileStatus.DRAFT
    source_status: SourceStatus = SourceStatus.OK
    base_updated_at: str | None = None  # 乐观锁


class DocumentSection(BaseModel):
    section_id: str
    document_id: str
    parent_section_id: str | None = None
    title: str
    heading_level: int
    section_path: str
    source_anchor: str = ""  # chunk_id
    content_head: str = ""
    sort_no: int = 0


class BusinessCategory(BaseModel):
    id: str | None = None
    name: str
    parent_id: str | None = None
    sort_order: int = 0
    enabled: bool = True
    description: str = ""


class BusinessEntity(BaseModel):
    id: str | None = None
    entity_type: str = "product"
    standard_name: str
    standard_code: str = ""
    aliases: list[str] = []
    description: str = ""
    scope: Literal["CN", "EN"] = "CN"
    enabled: bool = True


class BusinessKeyword(BaseModel):
    id: str | None = None
    standard_text: str
    aliases: list[str] = []
    is_core: bool = False
    weight: float = 0.5
    enabled: bool = True
    source: Literal["MANUAL", "AI"] = "MANUAL"
    review_status: Literal["PENDING", "CONFIRMED"] = "CONFIRMED"
    document_ids: list[str] = []


class ExampleQuestion(BaseModel):
    id: str | None = None
    document_id: str
    question: str
    section_id: str | None = None
    source: Literal["MANUAL", "AI"] = "MANUAL"
    enabled: bool = True
    review_status: Literal["PENDING", "CONFIRMED"] = "PENDING"


class AttributeDefinition(BaseModel):
    id: str | None = None
    template_id: str
    code: str
    name: str
    value_type: ValueType
    enum_options: list[str] = []
    required: bool = False
    searchable: bool = True
    filterable: bool = False
    sort_order: int = 0


class AttributeTemplate(BaseModel):
    id: str | None = None
    name: str
    definitions: list[AttributeDefinition] = []


class ScopeConfig(BaseModel):
    id: str | None = None
    name: str
    cn_en: Literal["CN", "EN"] = "CN"
    kb_ids: list[str] = []
    document_ids: list[str] | None = None  # None=全部文档；[]=显式空
    tag_ids: list[str] | None = None
    enabled: bool = True


class KnowledgeScope(BaseModel):
    scope_type: ScopeType
    kb_ids: list[str] = []
    document_ids: list[str] | None = None
    tag_ids: list[str] | None = None
    cn_en: str = "CN"
    config_name: str = ""
    invalid_refs: list[str] = []


class DocumentCandidate(BaseModel):
    knowledge_id: str
    knowledge_base_id: str
    title: str
    rank: int = 0
    score: float = 0.0
    channel_ranks: dict[str, int | None] = {}
    matched_entities: list[str] = []
    matched_keywords: list[str] = []
    matched_aliases: list[str] = []
    matched_example_questions: list[str] = []
    matched_tags: list[str] = []
    reasons: list[str] = []


class RetrievalEvidence(BaseModel):
    chunk_id: str
    knowledge_id: str
    knowledge_base_id: str
    knowledge_title: str = ""
    content: str
    score: float = 0.0
    match_type: int | None = None
    section_id: str | None = None
    citation_no: int | None = None


class QueryAnalysis(BaseModel):
    original_query: str
    entities: list[str] = []
    aliases: list[str] = []
    keywords: list[str] = []
    matched_tag_names: list[str] = []
    protected_tokens: list[str] = []  # 数值/版本/型号等不参与展开


class RetrievalDiagnostics(BaseModel):
    channels_used: list[str] = []
    channel_skipped: dict[str, str] = {}  # channel -> reason
    weknora_calls: list[dict] = []
    fusion_weights: dict[str, float] = {}
    degraded_reason: str | None = None
    scope_violation_dropped: int = 0
    doc_candidates_considered: int = 0


class RetrievalPlan(BaseModel):
    retrieval_id: str
    query: str
    requested_mode: RetrievalMode
    effective_mode: RetrievalMode
    scope: KnowledgeScope
    analysis: QueryAnalysis
    candidates: list[DocumentCandidate] = []
    ambiguous_entities: list[str] = []


class RetrievalResult(BaseModel):
    plan: RetrievalPlan
    evidences: list[RetrievalEvidence] = []
    status: RetrievalStatus
    elapsed_ms: dict[str, int] = {"doc_ms": 0, "content_ms": 0}
    diagnostics: RetrievalDiagnostics = RetrievalDiagnostics()
    trace_url: str | None = None


class ProfileVersionInfo(BaseModel):
    version_id: str
    document_id: str
    version_no: int
    status: str
    change_note: str = ""
    created_at: str
    created_by: str = ""


class AIEnrichmentSuggestion(BaseModel):
    summary: str = ""
    keywords: list[str] = []
    suggested_entities: list[str] = []
    suggested_tags: list[str] = []
    suggested_categories: list[str] = []
    example_questions: list[str] = []
    suggested_attributes: dict[str, Any] = {}
    warnings: list[str] = []
    coverage: str = ""  # 内容覆盖范围说明
    model: str = ""
    prompt_version: str = "v1"
