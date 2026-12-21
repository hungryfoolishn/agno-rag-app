"""业务治理服务：分类 / 实体与别名 / 业务关键词 / 典型问题 / 动态属性。

同步 SQLAlchemy 实现；别名归一化 casefold+strip；关键词完整概念保护在 retrieval 层。
"""
import logging
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from .contracts import (AttributeDefinition, AttributeTemplate, BusinessCategory,
                        BusinessEntity, BusinessKeyword, ExampleQuestion, ValueType)
from .database import get_session
from .models import (DiAttributeDefinition, DiAttributeTemplate, DiCategory,
                     DiDocumentAttribute, DiEntity, DiEntityAlias, DiExampleQuestion,
                     DiKeyword, DiKeywordDocument)

logger = logging.getLogger(__name__)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def norm(text: str) -> str:
    return text.strip().casefold()


# ---------------- 分类 ----------------

class CategoryService:
    @staticmethod
    def _path(s: Session, parent_id: str | None) -> str:
        if not parent_id:
            return "/"
        p = s.get(DiCategory, parent_id)
        if p is None:
            raise ValueError("parent category not found")
        return f"{p.path.rstrip('/')}/{p.name}"

    @staticmethod
    def _check_cycle(s: Session, cat_id: str, new_parent_id: str | None):
        cur = new_parent_id
        seen = set()
        while cur:
            if cur == cat_id:
                raise ValueError("循环引用：不能把分类挂到自己或其子分类下")
            if cur in seen:
                raise ValueError("分类父链存在环")
            seen.add(cur)
            row = s.get(DiCategory, cur)
            cur = row.parent_id if row else None

    @classmethod
    def list_tree(cls, s: Session) -> list[dict]:
        rows = s.execute(select(DiCategory).order_by(DiCategory.sort_order, DiCategory.name)).scalars().all()
        return [{"id": r.id, "name": r.name, "parent_id": r.parent_id, "path": r.path,
                 "sort_order": r.sort_order, "enabled": r.enabled, "description": r.description}
                for r in rows]

    @classmethod
    def create(cls, s: Session, data: BusinessCategory) -> dict:
        path = cls._path(s, data.parent_id)
        row = DiCategory(name=data.name.strip(), parent_id=data.parent_id, path=path,
                         sort_order=data.sort_order, enabled=data.enabled,
                         description=data.description)
        s.add(row)
        s.commit()
        return {"id": row.id, "name": row.name, "path": row.path}

    @classmethod
    def update(cls, s: Session, cat_id: str, data: BusinessCategory) -> dict:
        row = s.get(DiCategory, cat_id)
        if row is None:
            raise LookupError("分类不存在")
        cls._check_cycle(s, cat_id, data.parent_id)
        row.name = data.name.strip()
        row.parent_id = data.parent_id
        row.path = cls._path(s, data.parent_id)
        row.sort_order = data.sort_order
        row.enabled = data.enabled
        row.description = data.description
        s.commit()
        return {"id": row.id, "name": row.name, "path": row.path}

    @classmethod
    def delete(cls, s: Session, cat_id: str):
        row = s.get(DiCategory, cat_id)
        if row is None:
            raise LookupError("分类不存在")
        children = s.execute(select(DiCategory).where(DiCategory.parent_id == cat_id)).scalars().first()
        if children:
            raise ValueError("存在子分类，禁止删除")
        from .models import DiProfile
        used = s.execute(select(DiProfile).where(DiProfile.category_id == cat_id)).scalars().first()
        if used:
            raise ValueError("分类已关联文档，禁止删除（请先解除关联或停用）")
        s.delete(row)
        s.commit()


# ---------------- 实体与别名 ----------------

class EntityService:
    @staticmethod
    def _upsert_aliases(s: Session, entity: DiEntity, aliases: list[str]) -> list[str]:
        """返回冲突提示（同名别名已属于其他实体）。"""
        warnings = []
        for alias in aliases:
            n = norm(alias)
            if not n:
                continue
            dup_self = s.execute(select(DiEntityAlias).where(
                DiEntityAlias.entity_id == entity.id, DiEntityAlias.alias_norm == n)).scalar_one_or_none()
            if dup_self:
                continue  # 同实体去重
            conflict = s.execute(select(DiEntityAlias).where(DiEntityAlias.alias_norm == n)).scalars().first()
            if conflict:
                other = s.get(DiEntity, conflict.entity_id)
                warnings.append(f"别名「{alias}」已属于实体「{other.standard_name if other else '?'}」（一词多义，检索时将同时召回）")
            s.add(DiEntityAlias(entity_id=entity.id, alias=alias.strip(), alias_norm=n))
        return warnings

    @classmethod
    def create(cls, s: Session, data: BusinessEntity) -> dict:
        row = DiEntity(entity_type=data.entity_type, standard_name=data.standard_name.strip(),
                       standard_code=data.standard_code, description=data.description,
                       scope=data.scope, enabled=data.enabled, updated_at=_now())
        s.add(row)
        s.flush()
        warnings = cls._upsert_aliases(s, row, data.aliases + [data.standard_name])
        s.commit()
        return {"id": row.id, "warnings": warnings}

    @classmethod
    def update(cls, s: Session, entity_id: str, data: BusinessEntity) -> dict:
        row = s.get(DiEntity, entity_id)
        if row is None:
            raise LookupError("实体不存在")
        row.entity_type = data.entity_type
        row.standard_name = data.standard_name.strip()
        row.standard_code = data.standard_code
        row.description = data.description
        row.scope = data.scope
        row.enabled = data.enabled
        row.updated_at = _now()
        warnings = cls._upsert_aliases(s, row, data.aliases + [data.standard_name])
        s.commit()
        return {"id": row.id, "warnings": warnings}

    @staticmethod
    def delete(s: Session, entity_id: str):
        row = s.get(DiEntity, entity_id)
        if row is None:
            raise LookupError("实体不存在")
        s.delete(row)
        s.commit()

    @staticmethod
    def add_alias(s: Session, entity_id: str, alias: str) -> list[str]:
        row = s.get(DiEntity, entity_id)
        if row is None:
            raise LookupError("实体不存在")
        warnings = EntityService._upsert_aliases(s, row, [alias])
        s.commit()
        return warnings

    @staticmethod
    def remove_alias(s: Session, alias_id: str):
        row = s.get(DiEntityAlias, alias_id)
        if row:
            s.delete(row)
            s.commit()

    @staticmethod
    def list_all(s: Session, scope: str | None = None) -> list[dict]:
        q = select(DiEntity)
        if scope:
            q = q.where(DiEntity.scope == scope)
        rows = s.execute(q.order_by(DiEntity.standard_name)).scalars().all()
        alias_rows = s.execute(select(DiEntityAlias)).scalars().all()
        by_entity: dict = {}
        for a in alias_rows:
            by_entity.setdefault(a.entity_id, []).append(
                {"id": a.id, "alias": a.alias, "norm": a.alias_norm})
        return [{"id": r.id, "entity_type": r.entity_type, "standard_name": r.standard_name,
                 "standard_code": r.standard_code, "description": r.description,
                 "scope": r.scope, "enabled": r.enabled, "aliases": by_entity.get(r.id, [])}
                for r in rows]

    @staticmethod
    def find_by_name(s: Session, name: str, scope: str = "CN") -> list[dict]:
        """按标准名/别名查实体（用于查询理解）。"""
        n = norm(name)
        rows = s.execute(
            select(DiEntity, DiEntityAlias.alias).join(
                DiEntityAlias, DiEntityAlias.entity_id == DiEntity.id, isouter=True)
            .where(DiEntity.enabled == True, DiEntity.scope == scope)).all()  # noqa: E712
        out = []
        for ent, alias in rows:
            if norm(ent.standard_name) == n or (alias and norm(alias) == n):
                out.append({"id": ent.id, "standard_name": ent.standard_name,
                            "matched_via": "standard" if norm(ent.standard_name) == n else (alias or "")})
        # 去重
        seen = set()
        uniq = []
        for x in out:
            if x["id"] not in seen:
                seen.add(x["id"])
                uniq.append(x)
        return uniq


# ---------------- 业务关键词 ----------------

class KeywordService:
    @staticmethod
    def create(s: Session, data: BusinessKeyword) -> dict:
        row = DiKeyword(standard_text=data.standard_text.strip(), aliases=data.aliases,
                        is_core=data.is_core, weight=max(0.0, min(1.0, data.weight)),
                        enabled=data.enabled, source=data.source,
                        review_status=data.review_status, created_at=_now())
        s.add(row)
        s.flush()
        for did in data.document_ids:
            s.add(DiKeywordDocument(keyword_id=row.id, document_id=did))
        s.commit()
        return {"id": row.id}

    @staticmethod
    def update(s: Session, kw_id: str, data: BusinessKeyword) -> dict:
        row = s.get(DiKeyword, kw_id)
        if row is None:
            raise LookupError("关键词不存在")
        row.standard_text = data.standard_text.strip()
        row.aliases = data.aliases
        row.is_core = data.is_core
        row.weight = max(0.0, min(1.0, data.weight))
        row.enabled = data.enabled
        row.review_status = data.review_status
        s.execute(select(DiKeywordDocument).where(DiKeywordDocument.keyword_id == kw_id)).scalars().all()
        s.query(DiKeywordDocument).filter(DiKeywordDocument.keyword_id == kw_id).delete()
        for did in data.document_ids:
            s.add(DiKeywordDocument(keyword_id=kw_id, document_id=did))
        s.commit()
        return {"id": row.id}

    @staticmethod
    def delete(s: Session, kw_id: str):
        row = s.get(DiKeyword, kw_id)
        if row:
            s.delete(row)
            s.commit()

    @staticmethod
    def list_all(s: Session) -> list[dict]:
        rows = s.execute(select(DiKeyword).order_by(DiKeyword.standard_text)).scalars().all()
        links = s.execute(select(DiKeywordDocument)).scalars().all()
        by_kw: dict = {}
        for l in links:
            by_kw.setdefault(l.keyword_id, []).append(l.document_id)
        return [{"id": r.id, "standard_text": r.standard_text, "aliases": r.aliases,
                 "is_core": r.is_core, "weight": r.weight, "enabled": r.enabled,
                 "source": r.source, "review_status": r.review_status,
                 "document_ids": by_kw.get(r.id, [])} for r in rows]

    @staticmethod
    def match_query(s: Session, query: str, scope: str = "CN") -> list[dict]:
        """完整业务概念匹配（最长优先，保护包含关系）。

        返回按文本长度降序的命中关键词；'非自愿退票' 优先于 '退票'。
        """
        rows = s.execute(select(DiKeyword).where(DiKeyword.enabled == True)).scalars().all()  # noqa: E712
        q = norm(query)
        candidates: list[tuple[str, float, DiKeyword, str]] = []  # (text, weight, row, matched_form)
        for r in rows:
            for form in [r.standard_text] + list(r.aliases or []):
                n = norm(form)
                if n and n in q:
                    candidates.append((n, r.weight, r, form))
        # 最长优先，已被更长概念覆盖的短词不再计入
        candidates.sort(key=lambda x: len(x[0]), reverse=True)
        used_spans: list[tuple[int, int]] = []
        out = []
        for n, weight, row, form in candidates:
            start = q.find(n)
            span = (start, start + len(n))
            if any(not (span[1] <= u[0] or span[0] >= u[1]) for u in used_spans):
                continue  # 与更长概念重叠，跳过
            used_spans.append(span)
            out.append({"id": row.id, "standard_text": row.standard_text,
                        "matched_form": form, "is_core": row.is_core, "weight": weight})
        return out


# ---------------- 典型问题 ----------------

class QuestionService:
    @staticmethod
    def create(s: Session, data: ExampleQuestion) -> dict:
        row = DiExampleQuestion(document_id=data.document_id, question=data.question.strip(),
                                section_id=data.section_id, source=data.source,
                                enabled=data.enabled, review_status=data.review_status,
                                created_at=_now())
        s.add(row)
        s.commit()
        return {"id": row.id}

    @staticmethod
    def update(s: Session, qid: str, data: ExampleQuestion) -> dict:
        row = s.get(DiExampleQuestion, qid)
        if row is None:
            raise LookupError("典型问题不存在")
        row.question = data.question.strip()
        row.section_id = data.section_id
        row.enabled = data.enabled
        row.review_status = data.review_status
        s.commit()
        return {"id": row.id}

    @staticmethod
    def delete(s: Session, qid: str):
        row = s.get(DiExampleQuestion, qid)
        if row:
            s.delete(row)
            s.commit()

    @staticmethod
    def batch_enable(s: Session, ids: list[str], enabled: bool) -> int:
        n = 0
        for qid in ids:
            row = s.get(DiExampleQuestion, qid)
            if row:
                row.enabled = enabled
                n += 1
        s.commit()
        return n

    @staticmethod
    def list_by_document(s: Session, document_id: str) -> list[dict]:
        rows = s.execute(select(DiExampleQuestion).where(
            DiExampleQuestion.document_id == document_id).order_by(DiExampleQuestion.created_at)).scalars().all()
        return [{"id": r.id, "document_id": r.document_id, "question": r.question,
                 "section_id": r.section_id, "source": r.source, "enabled": r.enabled,
                 "review_status": r.review_status} for r in rows]

    @staticmethod
    def list_enabled(s: Session, document_ids: list[str] | None = None) -> list[dict]:
        q = select(DiExampleQuestion).where(DiExampleQuestion.enabled == True)  # noqa: E712
        if document_ids is not None:
            q = q.where(DiExampleQuestion.document_id.in_(document_ids))
        rows = s.execute(q).scalars().all()
        return [{"id": r.id, "document_id": r.document_id, "question": r.question} for r in rows]


# ---------------- 动态属性 ----------------

def validate_value(defn: DiAttributeDefinition, value) -> str:
    t = defn.value_type
    if value is None or value == "":
        if defn.required:
            raise ValueError(f"属性 {defn.name} 必填")
        return ""
    v = str(value)
    if t == ValueType.NUMBER:
        float(v)
    elif t == ValueType.BOOLEAN:
        if v.lower() not in ("true", "false", "1", "0"):
            raise ValueError(f"属性 {defn.name} 需为布尔值")
    elif t == ValueType.ENUM:
        if v not in (defn.enum_options or []):
            raise ValueError(f"属性 {defn.name} 取值必须是 {defn.enum_options}")
    elif t == ValueType.MULTI_SELECT:
        for item in [x.strip() for x in v.split(",") if x.strip()]:
            if item not in (defn.enum_options or []):
                raise ValueError(f"属性 {defn.name} 选项 {item} 不在枚举内")
    return v


class AttributeService:
    @staticmethod
    def create_template(s: Session, data: AttributeTemplate) -> dict:
        row = DiAttributeTemplate(name=data.name)
        s.add(row)
        s.flush()
        for d in data.definitions:
            s.add(DiAttributeDefinition(template_id=row.id, code=d.code, name=d.name,
                                        value_type=d.value_type, enum_options=d.enum_options,
                                        required=d.required, searchable=d.searchable,
                                        filterable=d.filterable, sort_order=d.sort_order))
        s.commit()
        return {"id": row.id}

    @staticmethod
    def add_definition(s: Session, template_id: str, data: AttributeDefinition) -> dict:
        s.add(DiAttributeDefinition(template_id=template_id, code=data.code, name=data.name,
                                    value_type=data.value_type, enum_options=data.enum_options,
                                    required=data.required, searchable=data.searchable,
                                    filterable=data.filterable, sort_order=data.sort_order))
        s.commit()
        return {"ok": True}

    @staticmethod
    def list_templates(s: Session) -> list[dict]:
        trows = s.execute(select(DiAttributeTemplate)).scalars().all()
        drows = s.execute(select(DiAttributeDefinition).order_by(DiAttributeDefinition.sort_order)).scalars().all()
        by_t: dict = {}
        for d in drows:
            by_t.setdefault(d.template_id, []).append(
                {"id": d.id, "code": d.code, "name": d.name, "value_type": d.value_type,
                 "enum_options": d.enum_options, "required": d.required,
                 "searchable": d.searchable, "filterable": d.filterable, "sort_order": d.sort_order})
        return [{"id": t.id, "name": t.name, "definitions": by_t.get(t.id, [])} for t in trows]

    @staticmethod
    def set_document_attributes(s: Session, document_id: str, values: dict[str, str]) -> dict:
        """按模板定义校验后写入（新增业务字段无需改代码）。"""
        from .models import DiProfile
        prof = s.execute(select(DiProfile).where(DiProfile.document_id == document_id)).scalar_one_or_none()
        template_id = (prof.payload or {}).get("attribute_template_id") if prof else None
        errors = []
        if template_id:
            defs = s.execute(select(DiAttributeDefinition).where(
                DiAttributeDefinition.template_id == template_id)).scalars().all()
            for d in defs:
                if d.code in values:
                    try:
                        values[d.code] = validate_value(d, values[d.code])
                    except ValueError as e:
                        errors.append(str(e))
        for code, value in values.items():
            if any(code in e for e in errors):
                continue
            row = s.execute(select(DiDocumentAttribute).where(
                DiDocumentAttribute.document_id == document_id,
                DiDocumentAttribute.code == code)).scalar_one_or_none()
            if row:
                row.value = str(value)
            else:
                s.add(DiDocumentAttribute(document_id=document_id, code=code, value=str(value)))
        s.commit()
        return {"ok": not errors, "errors": errors}

    @staticmethod
    def get_document_attributes(s: Session, document_id: str) -> dict:
        rows = s.execute(select(DiDocumentAttribute).where(
            DiDocumentAttribute.document_id == document_id)).scalars().all()
        return {r.code: r.value for r in rows}


def seed_default_templates(s: Session):
    """预置两套可编辑模板（幂等）。"""
    if s.execute(select(DiAttributeTemplate).where(DiAttributeTemplate.name == "设备产品模板")).scalar_one_or_none():
        return
    AttributeService.create_template(s, AttributeTemplate(name="设备产品模板", definitions=[
        AttributeDefinition(template_id="", code="product_model", name="产品型号", value_type=ValueType.TEXT, required=False),
        AttributeDefinition(template_id="", code="firmware_version", name="固件版本", value_type=ValueType.TEXT),
        AttributeDefinition(template_id="", code="throughput", name="吞吐量", value_type=ValueType.TEXT),
        AttributeDefinition(template_id="", code="warranty_years", name="保修年限", value_type=ValueType.NUMBER),
        AttributeDefinition(template_id="", code="device_class", name="设备类别", value_type=ValueType.ENUM,
                            enum_options=["网络设备", "安全设备", "充电设备", "存储设备"]),
    ]))
    AttributeService.create_template(s, AttributeTemplate(name="航空业务模板", definitions=[
        AttributeDefinition(template_id="", code="policy_no", name="政策编号", value_type=ValueType.TEXT),
        AttributeDefinition(template_id="", code="effective_date", name="生效日期", value_type=ValueType.DATE),
        AttributeDefinition(template_id="", code="refund_type", name="退票类型", value_type=ValueType.MULTI_SELECT,
                            enum_options=["自愿退票", "非自愿退票"]),
        AttributeDefinition(template_id="", code="intl_domestic", name="国内/国际", value_type=ValueType.ENUM,
                            enum_options=["国内", "国际"]),
    ]))
