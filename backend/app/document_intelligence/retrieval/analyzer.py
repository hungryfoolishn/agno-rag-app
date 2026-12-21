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
    entities, aliases = [], []
    seen_ent = set()

    def match(cand: str):
        cand = cand.strip()
        if len(cand) < 2:
            return
        for ent in EntityService.find_by_name(s, cand, scope=cn_en):
            if ent["id"] not in seen_ent:
                seen_ent.add(ent["id"])
                if ent["matched_via"] == "standard":
                    entities.append(ent["standard_name"])
                else:
                    aliases.append(ent["matched_via"])
                    entities.append(ent["standard_name"])

    # 1) 保护 token 优先（产品型号/编号如 SL-GW4000 正是实体）
    for tok in protected:
        match(tok)
    # 2) 空格/标点切分的词 token（覆盖超长型号串）
    for tok in re.split(r"[\s，。？?,.!！]+", query):
        if tok and tok.lower() not in _STOPWORDS and not re.fullmatch(r"[\d.]+", tok):
            match(tok)
    # 3) 整句去停用词 + N-gram（最长优先滑动）
    cleaned = " ".join(w for w in re.split(r"[\s，。？?,.!！]+", query) if w.lower() not in _STOPWORDS)
    for text in {query, cleaned}:
        for width in range(8, 1, -1):
            for i in range(0, max(1, len(text) - width + 1)):
                cand = text[i:i + width]
                if re.fullmatch(r"[\d.]+", cand):  # 纯数字/小数不作为实体候选
                    continue
                match(cand)

    # 业务关键词（最长优先，概念保护在 service 内）
    kw_hits = KeywordService.match_query(s, query, scope=cn_en)
    keywords = [k["standard_text"] for k in kw_hits]
    return QueryAnalysis(original_query=query, entities=sorted(set(entities)),
                         aliases=sorted(set(aliases)), keywords=keywords,
                         protected_tokens=protected)
