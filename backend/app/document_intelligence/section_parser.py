"""章节结构提取：从 WeKnora chunks 的 Markdown 标题构建章节树。

无法可靠恢复时返回空树 + structure_available=False，文档级检索继续可用。
"""
import re

from .contracts import DocumentSection

_HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*$")


def build_sections(document_id: str, chunks: list[dict], source_revision: str) -> tuple[list[DocumentSection], bool]:
    """chunks 按 chunk_index 排序后扫描 Markdown 标题。

    section_path 形如 "标题A/标题B"；source_anchor 记录该标题所在 chunk_id。
    """
    ordered = sorted(chunks, key=lambda c: c.get("chunk_index") or 0)
    sections: list[DocumentSection] = []
    stack: list[tuple[int, DocumentSection]] = []  # (level, section)
    counter = 0
    found_any = False
    for ch in ordered:
        content = ch.get("content") or ""
        chunk_id = ch.get("id") or ""
        for line in content.splitlines():
            m = _HEADING.match(line.strip())
            if not m:
                continue
            level = len(m.group(1))
            title = m.group(2).strip()
            if not title:
                continue
            found_any = True
            counter += 1
            while stack and stack[-1][0] >= level:
                stack.pop()
            parent = stack[-1][1] if stack else None
            sec = DocumentSection(
                section_id=f"{document_id}:sec:{counter}",
                document_id=document_id,
                parent_section_id=parent.section_id if parent else None,
                title=title,
                heading_level=level,
                section_path=(parent.section_path + "/" if parent else "") + title,
                source_anchor=chunk_id,
                sort_no=counter,
            )
            sections.append(sec)
            stack.append((level, sec))
        # 记录 content_head 到其所属 section
        if stack and content.strip() and not sections[-1].content_head:
            sections[-1].content_head = content.strip()[:200]
    if not found_any:
        return [], False
    return sections, True


def sections_to_models(sections: list[DocumentSection], source_revision: str) -> list[dict]:
    return [s.model_dump() | {"source_revision": source_revision} for s in sections]
