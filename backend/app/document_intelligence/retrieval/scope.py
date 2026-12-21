"""范围解析：服务端可信配置 → KnowledgeScope。空/无效不自动扩大。"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..contracts import KnowledgeScope, ScopeType
from ..models import DiScopeConfig


def resolve_scope(s: Session, request_kb_ids: list[str] | None,
                  request_document_ids: list[str] | None = None,
                  cn_en: str = "CN") -> KnowledgeScope:
    """结合服务端配置与请求参数得到最终范围。

    - 服务端配置 = 授权上限（KB 级；document_ids 非空表示该 KB 内的可检索子集）
    - 请求范围必须 ⊆ 授权范围；交集为空 = EMPTY_SCOPE（零结果，不自动变全库）
    - request_kb_ids 为空 = 使用全部授权 KB
    """
    cfgs = s.execute(select(DiScopeConfig).where(
        DiScopeConfig.enabled == True, DiScopeConfig.cn_en == cn_en)).scalars().all()  # noqa: E712
    cfg_names = "; ".join(c.name for c in cfgs)
    if not cfgs:
        return KnowledgeScope(scope_type=ScopeType.UNCONFIGURED, cn_en=cn_en)

    allowed_kbs: set[str] = set()
    allowed_docs: dict[str, set[str] | None] = {}
    for c in cfgs:
        for kb in (c.kb_ids or []):
            allowed_kbs.add(kb)
            if c.document_ids is None:
                allowed_docs[kb] = None
            else:
                cur = allowed_docs.setdefault(kb, set()) or set()
                cur.update(c.document_ids)
                allowed_docs[kb] = cur

    invalid: list[str] = []
    req_kbs = [k for k in (request_kb_ids or []) if k]
    if req_kbs:
        invalid += [k for k in req_kbs if k not in allowed_kbs]
        req_kbs = [k for k in req_kbs if k in allowed_kbs]
        if not req_kbs:
            return KnowledgeScope(scope_type=ScopeType.INVALID_SCOPE, cn_en=cn_en,
                                  invalid_refs=invalid, config_name=cfg_names)
    else:
        req_kbs = sorted(allowed_kbs)
        if not req_kbs:
            return KnowledgeScope(scope_type=ScopeType.EMPTY_SCOPE, cn_en=cn_en, config_name=cfg_names)

    def doc_filter(kb: str, requested: set[str] | None) -> set[str] | None:
        """对该 KB 计算最终文档集合；None = 不限定。"""
        allowed = allowed_docs.get(kb)
        if requested is None:
            return allowed  # 请求未限定文档 → 服务端子集（或 None）
        if allowed is None:
            return requested  # KB 全授权 → 请求集合
        inter = requested & allowed
        return inter  # 可能为空 → EMPTY_SCOPE

    has_doc_filter = False
    final_docs: set[str] | None = None
    if request_document_ids is not None:
        requested = set(request_document_ids)
        merged: set[str] = set()
        all_none = all(allowed_docs.get(kb) is None for kb in req_kbs)
        for kb in req_kbs:
            f = doc_filter(kb, requested)
            if f is None:
                merged = set()  # 不限定时与限定混用 → 简化为按请求
                all_none = True
                break
            merged |= f
        if request_document_ids == []:
            return KnowledgeScope(scope_type=ScopeType.EMPTY_SCOPE, kb_ids=req_kbs,
                                  document_ids=[], cn_en=cn_en, config_name=cfg_names)
        if all_none:
            final_docs = requested
        else:
            final_docs = merged
            if not final_docs:
                return KnowledgeScope(scope_type=ScopeType.EMPTY_SCOPE, kb_ids=req_kbs,
                                      document_ids=[], cn_en=cn_en, config_name=cfg_names)
        has_doc_filter = True
    else:
        union: set[str] = set()
        unrestricted = False
        for kb in req_kbs:
            f = doc_filter(kb, None)
            if f is None:
                unrestricted = True
            else:
                union.update(f)
        final_docs = None if unrestricted else union
        has_doc_filter = not unrestricted
        if final_docs is not None and not final_docs:
            return KnowledgeScope(scope_type=ScopeType.EMPTY_SCOPE, kb_ids=req_kbs,
                                  document_ids=[], cn_en=cn_en, config_name=cfg_names)

    scope_type = ScopeType.AUTHORIZED_SUBSET if has_doc_filter else ScopeType.EXPLICIT_ALL_AUTHORIZED
    if invalid:
        scope_type = ScopeType.INVALID_SCOPE
    return KnowledgeScope(
        scope_type=scope_type, kb_ids=req_kbs,
        document_ids=sorted(final_docs) if final_docs is not None else None,
        cn_en=cn_en, invalid_refs=invalid, config_name=cfg_names)
