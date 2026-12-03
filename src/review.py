"""审查报告：串联解析、检测、评分与缺失检查，输出结构化报告。

ReviewReport 是门面（Facade）：对外只暴露 from_text / to_dict / to_text，
内部按「切分 -> 检测 -> 评分 -> 缺失检查」顺序调度各组件。
"""

from __future__ import annotations

import json
from pathlib import Path

from .parser import Clause, ClauseParser
from .rules import (
    MissingClause,
    MissingClauseChecker,
    Risk,
    RiskDetector,
    RiskRuleEngine,
    SEVERITY_CN,
    SeverityScorer,
)


class ReviewReport:
    """一份合同的完整审查结果。"""

    def __init__(
        self,
        title: str,
        clauses: list[Clause],
        risks: list[Risk],
        score: dict,
        missing: list[MissingClause],
    ) -> None:
        self.title = title
        self.clauses = clauses
        self.risks = risks
        self.score = score
        self.missing = missing

    @classmethod
    def from_text(
        cls,
        text: str,
        engine: RiskRuleEngine | None = None,
        checker: MissingClauseChecker | None = None,
    ) -> "ReviewReport":
        """一次调用完成全部审查流程。"""
        parser = ClauseParser()
        clauses = parser.parse(text)
        if not clauses:
            raise ValueError("未识别到任何条款，请检查合同文本格式（需含「第X条」）")

        detector = RiskDetector(engine)
        risks = detector.detect(clauses)
        score = SeverityScorer().score(risks, len(clauses))
        missing = (checker or MissingClauseChecker()).check(text)
        return cls(parser.preamble.splitlines()[0] if parser.preamble else "未命名合同", clauses, risks, score, missing)

    def to_dict(self) -> dict:
        """转成可 JSON 序列化的结构，便于接入 Web API。"""
        return {
            "title": self.title,
            "clause_count": len(self.clauses),
            "clauses": [c.to_dict() for c in self.clauses],
            "risks": [r.to_dict() for r in self.risks],
            "score": self.score,
            "missing_clauses": [m.to_dict() for m in self.missing],
        }

    def to_text(self) -> str:
        """生成人类可读的结构化审查报告。"""
        lines = [
            "=" * 60,
            f"合同审查报告：{self.title}",
            "=" * 60,
            f"条款总数：{len(self.clauses)}    风险点：{len(self.risks)}    缺失条款：{len(self.missing)}",
            f"整体评分：{self.score['score']}/100（{self.score['level']}）",
            f"风险分布：高 {self.score['counts']['high']} / 中 {self.score['counts']['medium']} / 低 {self.score['counts']['low']}",
            "",
            "【风险清单】",
        ]
        if self.risks:
            for risk in self.risks:
                lines.append(
                    f"  [{SEVERITY_CN[risk.severity]}] {risk.rule_code} {risk.rule_name} @ {risk.location}"
                )
                lines.append(f"      证据：{risk.evidence}")
                lines.append(f"      建议：{risk.suggestion}")
        else:
            lines.append("  未发现命中规则的风险条款。")

        lines.append("")
        lines.append("【缺失条款】")
        if self.missing:
            for item in self.missing:
                lines.append(f"  - {item.name}：{item.suggestion}")
        else:
            lines.append("  标准清单中的条款均已覆盖。")

        lines.append("")
        lines.append("提示：本报告由规则引擎生成，仅供辅助审阅，不构成法律意见。")
        return "\n".join(lines)

    def to_json(self, indent: int = 2) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=indent)

    def save(self, path: str | Path) -> Path:
        """保存 JSON 报告到指定路径。"""
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.to_json(), encoding="utf-8")
        return target
