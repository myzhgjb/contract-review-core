"""合同文本结构化解析：按条款编号切分，识别条款标题与正文。

中文合同的典型写法是「第X条 标题」+ 正文，本模块用正则定位条款标题行，
再根据相邻标题的位置切片，得到带序号、标题、正文和字符偏移的 Clause 对象。
字符偏移用于后续风险定位，保证报告里能精确指出风险出现在哪一条。
"""

from __future__ import annotations

import re
from dataclasses import dataclass


# 行首的「第X条」才视为条款起点，避免正文中的引用被误切。
CLAUSE_HEAD = re.compile(
    r"^[ \t]*(第[零〇一二三四五六七八九十百千\d]+条)[ \t]*(.*)$", re.MULTILINE
)
# 章标题单独剔除，避免混入上一条正文。
SECTION_HEAD = re.compile(r"^[ \t]*第[零〇一二三四五六七八九十百千\d]+章[^\n]*$", re.MULTILINE)
# 标题一般较短，且不以句末标点收尾。
TITLE_ENDINGS = ("。", "；", "，", ".", ";", ",")


@dataclass
class Clause:
    """一个条款：编号、标题、正文、在原文中的起止位置。"""

    index: int
    number: str
    title: str
    body: str
    start: int
    end: int

    @property
    def text(self) -> str:
        """供规则匹配使用的完整条款文本。"""
        parts = [self.number, self.title, self.body]
        return " ".join(p for p in parts if p).strip()

    def to_dict(self) -> dict:
        return {
            "index": self.index,
            "number": self.number,
            "title": self.title,
            "body": self.body.strip(),
            "start": self.start,
            "end": self.end,
        }


class ClauseParser:
    """按条款编号切分合同文本。

    parse() 返回 Clause 列表；首个条款之前的文字（合同名称、甲乙双方信息）
    保存在 preamble 属性中，不参与逐条风险匹配。
    """

    def __init__(self) -> None:
        self.preamble: str = ""

    def parse(self, text: str) -> list[Clause]:
        if not isinstance(text, str):
            raise TypeError("合同文本必须是字符串")

        matches = list(CLAUSE_HEAD.finditer(text))
        self.preamble = text[: matches[0].start()].strip() if matches else text.strip()

        clauses: list[Clause] = []
        for i, match in enumerate(matches):
            end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
            segment = SECTION_HEAD.sub("", text[match.end() : end]).strip()
            remainder = match.group(2).strip()

            # 「第一条 保密义务」中的「保密义务」识别为标题；
            # 若冒号后直接是长句，则整段都算正文。
            title = ""
            if remainder and len(remainder) <= 24 and not remainder.endswith(TITLE_ENDINGS):
                title = remainder

            clauses.append(
                Clause(
                    index=i + 1,
                    number=match.group(1),
                    title=title,
                    body=segment,
                    start=match.start(),
                    end=end,
                )
            )
        return clauses

    @staticmethod
    def snippet(clause: Clause, keyword: str, width: int = 16) -> str:
        """截取关键词附近的正文片段，便于在报告中展示证据。"""
        pos = clause.body.find(keyword)
        if pos < 0:
            return clause.body[: width * 2].strip()
        left = max(0, pos - width)
        right = min(len(clause.body), pos + len(keyword) + width)
        return ("…" if left > 0 else "") + clause.body[left:right].strip() + ("…" if right < len(clause.body) else "")
