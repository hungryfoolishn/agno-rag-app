"""Phase 2 数据基础单测：范围解析 / 关键词概念保护 / 别名冲突 / 乐观锁 / 发布隔离 / 同步幂等。"""
import os

import pytest

TEST_DB = os.getenv("DI_TEST_DATABASE_URL",
                    "postgresql+psycopg://di_app@127.0.0.1:15434/document_intelligence_test")


@pytest.fixture()
def session():
    from app.document_intelligence import config as dcfg
    from app.document_intelligence.database import get_session, init_schema
    from app.document_intelligence.models import ALL_TABLES, Base
    # 重连到测试库
    dcfg.DI_DATABASE_URL = TEST_DB
    from sqlalchemy import create_engine, text
    eng = create_engine(TEST_DB)
    Base.metadata.drop_all(eng)
    Base.metadata.create_all(eng)
    eng.dispose()
    s = get_session()
    # 测试库连接也指向 test db：get_engine 用 config.DI_DATABASE_URL —— 需重置
    yield s
    s.close()


# ---------- scope ----------

def test_scope_unconfigured(session):
    from app.document_intelligence.retrieval.scope import resolve_scope
    from app.document_intelligence.contracts import ScopeType
    scope = resolve_scope(session, None, None, "CN")
    assert scope.scope_type == ScopeType.UNCONFIGURED


def test_scope_authorized_subset(session):
    from app.document_intelligence.models import DiScopeConfig
    from app.document_intelligence.retrieval.scope import resolve_scope
    from app.document_intelligence.contracts import ScopeType
    session.add(DiScopeConfig(name="子集", cn_en="CN", kb_ids=["kb1"],
                              document_ids=["d1", "d2"]))
    session.commit()
    scope = resolve_scope(session, ["kb1"], ["d2", "d3"], "CN")
    assert scope.scope_type == ScopeType.AUTHORIZED_SUBSET
    assert scope.document_ids == ["d2"]  # 越权文档被过滤


def test_scope_empty_never_expands(session):
    from app.document_intelligence.models import DiScopeConfig
    from app.document_intelligence.retrieval.scope import resolve_scope
    from app.document_intelligence.contracts import ScopeType
    session.add(DiScopeConfig(name="空集", cn_en="CN", kb_ids=["kb1"], document_ids=[]))
    session.commit()
    scope = resolve_scope(session, ["kb1"], None, "CN")
    assert scope.scope_type == ScopeType.EMPTY_SCOPE
    scope2 = resolve_scope(session, ["kb1"], [], "CN")
    assert scope2.scope_type == ScopeType.EMPTY_SCOPE


def test_scope_invalid_kb(session):
    from app.document_intelligence.models import DiScopeConfig
    from app.document_intelligence.retrieval.scope import resolve_scope
    from app.document_intelligence.contracts import ScopeType
    session.add(DiScopeConfig(name="授权", cn_en="CN", kb_ids=["kb1"], document_ids=None))
    session.commit()
    scope = resolve_scope(session, ["kbX"], None, "CN")
    assert scope.scope_type == ScopeType.INVALID_SCOPE


def test_scope_cn_en_isolated(session):
    from app.document_intelligence.models import DiScopeConfig
    from app.document_intelligence.retrieval.scope import resolve_scope
    from app.document_intelligence.contracts import ScopeType
    session.add(DiScopeConfig(name="中文域", cn_en="CN", kb_ids=["kb-cn"], document_ids=None))
    session.commit()
    assert resolve_scope(session, None, None, "EN").scope_type == ScopeType.UNCONFIGURED


# ---------- 关键词概念保护 ----------

def test_keyword_full_concept_protection(session):
    from app.document_intelligence.contracts import BusinessKeyword
    from app.document_intelligence.governance_services import KeywordService
    KeywordService.create(session, BusinessKeyword(standard_text="退票", weight=0.5))
    KeywordService.create(session, BusinessKeyword(standard_text="自愿退票", weight=0.8))
    KeywordService.create(session, BusinessKeyword(standard_text="非自愿退票", weight=0.9, is_core=True))
    hits = KeywordService.match_query(session, "我的机票是非自愿退票，手续费怎么算")
    texts = [h["standard_text"] for h in hits]
    assert "非自愿退票" in texts
    assert "退票" not in texts  # 被更长概念覆盖，不重复计入
    hits2 = KeywordService.match_query(session, "我想自愿退票")
    texts2 = [h["standard_text"] for h in hits2]
    assert "自愿退票" in texts2
    assert "非自愿退票" not in texts2


# ---------- 实体别名 ----------

def test_alias_conflict_warning_and_dedup(session):
    from app.document_intelligence.contracts import BusinessEntity
    from app.document_intelligence.governance_services import EntityService
    r1 = EntityService.create(session, BusinessEntity(standard_name="昆仑数据库", aliases=["昆仑DB"]))
    r2 = EntityService.create(session, BusinessEntity(standard_name="天枢数据库", aliases=["昆仑DB"]))
    assert r2["warnings"], "同名别名应给出冲突提示（一词多义）"
    # 同实体重复添加去重
    w = EntityService.add_alias(session, r1["id"], "昆仑DB")
    ents = EntityService.list_all(session)
    kunlun = next(e for e in ents if e["standard_name"] == "昆仑数据库")
    norms = [a["norm"] for a in kunlun["aliases"]]
    assert len(norms) == len(set(norms))


def test_alias_case_normalization(session):
    from app.document_intelligence.contracts import BusinessEntity
    from app.document_intelligence.governance_services import EntityService
    r = EntityService.create(session, BusinessEntity(standard_name="StarLink GW", aliases=["SL-GW4000"]))
    found = EntityService.find_by_name(session, "sl-gw4000")
    assert found, "大小写归一化后应能命中别名"


# ---------- 乐观锁 / 发布隔离 ----------

@pytest.fixture()
def seeded_doc(session):
    from app.document_intelligence.models import DiDocument
    d = DiDocument(knowledge_base_id="kb1", knowledge_id="k1", title="昆仑数据库运维手册",
                   source_revision="hash1:t1", enable_status="enabled")
    session.add(d)
    session.commit()
    return d.id


def test_optimistic_lock(session, seeded_doc):
    from app.document_intelligence.contracts import (KnowledgeIdentity,
                                                     DocumentProfile, ProfileStatus)
    from app.document_intelligence.profile_service import save_profile
    p1 = DocumentProfile(document_id=seeded_doc, identity=KnowledgeIdentity(
        knowledge_base_id="kb1", knowledge_id="k1"), title="昆仑数据库运维手册",
        summary="测试摘要内容", status=ProfileStatus.DRAFT)
    r1 = save_profile(session, seeded_doc, p1, None)
    # 旧 base 修改 → 冲突
    p2 = DocumentProfile(document_id=seeded_doc, identity=KnowledgeIdentity(
        knowledge_base_id="kb1", knowledge_id="k1"), title="改",
        summary="测试摘要内容", status=ProfileStatus.DRAFT)
    with pytest.raises(PermissionError):
        save_profile(session, seeded_doc, p2, "stale-base")
    r2 = save_profile(session, seeded_doc, p2, r1["base_updated_at"])
    assert r2["base_updated_at"] != r1["base_updated_at"]


def test_draft_publish_isolation_and_rollback(session, seeded_doc):
    from app.document_intelligence.contracts import (KnowledgeIdentity,
                                                     DocumentProfile, ProfileStatus)
    from app.document_intelligence.profile_service import save_profile, get_profile
    from app.document_intelligence.publishing_service import publish, rollback, PublishError
    p = DocumentProfile(document_id=seeded_doc, identity=KnowledgeIdentity(
        knowledge_base_id="kb1", knowledge_id="k1"), title="昆仑数据库运维手册",
        summary="昆仑数据库运维摘要", keywords=[{"text": "慢查询阈值"}], status=ProfileStatus.DRAFT)
    r = save_profile(session, seeded_doc, p, None)
    # 发布前 published_payload 为空 → 草稿不参与检索
    from sqlalchemy import select
    from app.document_intelligence.models import DiProfile
    prof = session.execute(select(DiProfile).where(DiProfile.document_id == seeded_doc)).scalar_one()
    assert prof.published_payload is None
    # 校验拦截：缺关键词不允许发布
    p2 = DocumentProfile(document_id=seeded_doc, identity=KnowledgeIdentity(
        knowledge_base_id="kb1", knowledge_id="k1"), title="昆仑数据库运维手册",
        summary="", status=ProfileStatus.DRAFT)
    save_profile(session, seeded_doc, p2, r["base_updated_at"])
    with pytest.raises(PublishError):
        publish(session, seeded_doc, None)
    # 正常发布 → published_payload 生效
    p3 = DocumentProfile(document_id=seeded_doc, identity=KnowledgeIdentity(
        knowledge_base_id="kb1", knowledge_id="k1"), title="昆仑数据库运维手册",
        summary="昆仑数据库运维摘要", keywords=[{"text": "慢查询阈值"}], status=ProfileStatus.DRAFT)
    r3 = save_profile(session, seeded_doc, p3, r["base_updated_at"])
    res = publish(session, seeded_doc, r3["base_updated_at"])
    assert res["version_no"] == 1
    prof = session.execute(select(DiProfile).where(DiProfile.document_id == seeded_doc)).scalar_one()
    assert prof.published_payload["summary"] == "昆仑数据库运维摘要"
    # 回滚目标版本不存在
    from app.document_intelligence.publishing_service import rollback as rb
    with pytest.raises(LookupError):
        rb(session, seeded_doc, 99)


def test_category_cycle(session):
    from app.document_intelligence.contracts import BusinessCategory
    from app.document_intelligence.governance_services import CategoryService
    a = CategoryService.create(session, BusinessCategory(name="数据库"))
    b = CategoryService.create(session, BusinessCategory(name="关系型", parent_id=a["id"]))
    with pytest.raises(ValueError):
        CategoryService.update(session, a["id"],
                               BusinessCategory(name="数据库", parent_id=b["id"]))


def test_category_delete_with_children_blocked(session):
    from app.document_intelligence.contracts import BusinessCategory
    from app.document_intelligence.governance_services import CategoryService
    a = CategoryService.create(session, BusinessCategory(name="网络"))
    CategoryService.create(session, BusinessCategory(name="路由器", parent_id=a["id"]))
    with pytest.raises(ValueError):
        CategoryService.delete(session, a["id"])


# ---------- 同步幂等（mock client） ----------

class FakeClient:
    def __init__(self, docs):
        self.docs = docs

    async def list_knowledge_bases(self):
        return [{"id": "kb1"}]

    async def list_knowledge(self, kb_id):
        return self.docs


@pytest.mark.asyncio
async def test_sync_idempotent_and_change_detect(session):
    from app.document_intelligence.sync_service import sync_documents
    docs = [{"id": "k1", "title": "昆仑", "file_hash": "h1", "updated_at": "t1",
             "parse_status": "completed", "enable_status": "enabled", "file_type": "md"}]
    s1 = await sync_documents(FakeClient(docs), ["kb1"], session)
    assert s1["created"] == 1
    s2 = await sync_documents(FakeClient(docs), ["kb1"], session)
    assert s2["created"] == 0 and s2["unchanged"] == 1
    docs[0]["updated_at"] = "t2"  # 内容变化
    s3 = await sync_documents(FakeClient(docs), ["kb1"], session)
    assert s3["updated"] == 1


@pytest.mark.asyncio
async def test_sync_failure_no_false_delete(session):
    """列表调用失败时不把未返回文档标记删除。"""
    from app.document_intelligence.sync_service import sync_documents
    docs = [{"id": "k1", "title": "昆仑", "file_hash": "h1", "updated_at": "t1"}]
    await sync_documents(FakeClient(docs), ["kb1"], session)

    class FailingClient(FakeClient):
        async def list_knowledge(self, kb_id):
            from app.weknora_client import WeKnoraError
            raise WeKnoraError("weknora down")

    s2 = await sync_documents(FailingClient(docs), ["kb1"], session)
    assert s2["errors"], "失败应被记录"
    from sqlalchemy import select
    from app.document_intelligence.models import DiDocument
    row = session.execute(select(DiDocument).where(DiDocument.knowledge_id == "k1")).scalar_one()
    assert row.missing_since == "", "同步失败不得误删"
