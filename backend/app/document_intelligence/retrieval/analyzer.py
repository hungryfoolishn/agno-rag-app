"""查询理解：确定性规则（无 LLM 调用）。实体/别名/关键词/保护 Token。"""
import re

from sqlalchemy.orm import Session

from ..contracts import QueryAnalysis
from ..governance_services import EntityService, KeywordService

# 数值/版本/型号/编号等保护：不被当作可展开的分词
_PROTECT = re.compile(
    r"[A-Z]{2,}[-_]?\d+|v?\d+\.\d+(\.\d+)?|\d+(k|K|G|T|bps|m|ms|s|min|h|小时|分钟|秒|天|年)?|"
    r"[A-Z]{1,4}-\d+|\d{3,}")

_STOPWORDS = {"请问", "是多少", "什么", "多少", "如何", "怎么", "的", "了", "吗", "呢", "以及", "还有", "和",
              "tell", "me", "what", "how", "is", "the", "of", "please"}


def analyze(s: Session, query: str, cn_en: str = "CN") -> QueryAnalysis:
    protected = sorted(set(m.group(0) for m in _PROTECT.finditer(query)))
    # 实体：标准名与别名（保护：保护 token 中含实体词也算命中，如 SL-GW4000）
    entities, aliases = [], []
    # 用整个 query 及其去停用词形式做匹配
    variants = {query}
    cleaned = " ".join(w for w in re.split(r"[\s，。？?,.!！]+", query) if w.lower() not in _STOPWORDS)
    variants.add(cleaned)
    seen_ent = set()
    for v in variants:
        # 尝试整串与 N-gram（最长 8 字滑动）匹配，保护完整概念
        text = v
        for width in range(8, 1, -1):
            for i in range(0, max(1, len(text) - width + 1)):
                cand = text[i:i + width]
                if len(cand.strip()) < 2 or cand.strip() in protected:
                    continue
                for ent in EntityService.find_by_name(s, cand, scope=cn_en):
                    if ent["id"] not in seen_ent:
                        seen_ent.add(ent["id"])
                        if ent["matched_via"] == "standard":
                            entities.append(ent["standard_name"])
                        else:
                            aliases.append(ent["matched_via"])
                            entities.append(ent["standard_name"])
    # 业务关键词（最长优先，概念保护在 service 内）
    kw_hits = KeywordService.match_query(s, query, scope=cn_en)
    keywords = [k["standard_text"] for k in kw_hits]
    return QueryAnalysis(original_query=query, entities=sorted(set(entities)),
                         aliases=sorted(set(aliases)), keywords=keywords,
                         protected_tokens=protected)
