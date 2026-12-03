"""风险规则引擎：规则集、逐条款检测、风险评分与缺失条款检查。

规则采用「关键词 + 可选正则 + 风险等级 + 修改建议」的可配置结构，
不依赖任何外部模型或网络。业务方可以通过 load() 注入自己的规则集。
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .parser import Clause, ClauseParser


SEVERITY_WEIGHT = {"high": 10, "medium": 5, "low": 2}
SEVERITY_CN = {"high": "高", "medium": "中", "low": "低"}


@dataclass
class RiskRule:
    """一条可配置的风险规则。"""

    code: str
    name: str
    keywords: list[str]
    severity: str
    suggestion: str
    match_all: bool = False
    pattern: str = ""

    def __post_init__(self) -> None:
        if self.severity not in SEVERITY_WEIGHT:
            raise ValueError(f"未知风险等级: {self.severity}")
        if not self.keywords and not self.pattern:
            raise ValueError(f"规则 {self.code} 缺少关键词或正则")

    def matches(self, text: str) -> tuple[bool, list[str]]:
        """返回 (是否命中, 命中的关键词列表)。"""
        hits = [k for k in self.keywords if k in text]
        keyword_ok = len(hits) == len(self.keywords) if self.match_all else bool(hits)
        pattern_ok = bool(re.search(self.pattern, text)) if self.pattern else True
        return keyword_ok and pattern_ok, hits


# 内置规则集：覆盖常见的「偏甲方」高危条款。
DEFAULT_RULES: list[dict] = [
    {
        "code": "R01",
        "name": "单方解除权",
        "keywords": ["有权单方解除", "可随时解除", "单方解除劳动合同"],
        "severity": "high",
        "suggestion": "改为双方协商一致解除，或列明用人单位可解除的具体情形与提前通知期。",
    },
    {
        "code": "R02",
        "name": "无限责任",
        "keywords": ["无限责任", "承担一切损失", "无条件赔偿"],
        "severity": "high",
        "suggestion": "增加责任上限（如不超过合同总金额）并排除间接损失。",
    },
    {
        "code": "R03",
        "name": "自动续约",
        "keywords": ["自动续约", "自动顺延", "期满自动延长"],
        "severity": "medium",
        "suggestion": "改为期满前 30 日双方书面确认续签，避免被动续约。",
    },
    {
        "code": "R04",
        "name": "管辖地不利",
        "keywords": ["甲方所在地", "用人单位所在地"],
        "pattern": r"(甲方所在地|用人单位所在地).{0,12}(法院|仲裁)",
        "severity": "medium",
        "suggestion": "改为合同履行地或劳动者住所地管辖，或采用双方共同认可的仲裁机构。",
    },
    {
        "code": "R05",
        "name": "违约金畸高",
        "keywords": ["违约金"],
        "pattern": r"违约金[^\n。；]{0,30}([3-9]\d*\s*倍|每日\s*\d+|百分之[3-9])",
        "severity": "high",
        "suggestion": "违约金应与实际损失相当，建议按 LPR 或实际损失为上限重新约定。",
    },
    {
        "code": "R06",
        "name": "单方变更权",
        "keywords": ["单方变更", "单方调整", "有权调整岗位"],
        "severity": "medium",
        "suggestion": "岗位、薪酬等核心条款变更应经双方书面同意。",
    },
    {
        "code": "R07",
        "name": "权利放弃",
        "keywords": ["放弃仲裁", "放弃诉讼", "不得主张"],
        "severity": "low",
        "suggestion": "删除预先放弃救济权利的表述，保留法定争议解决渠道。",
    },
    {
        "code": "R08",
        "name": "竞业限制过宽",
        "keywords": ["竞业限制", "所有企业", "两年"],
        "match_all": True,
        "severity": "medium",
        "suggestion": "限定竞业范围、地域与期限（一般不超过两年），并约定补偿金。",
    },
]


@dataclass
class Risk:
    """检测出的一个风险点。"""

    clause_index: int
    location: str
    rule_code: str
    rule_name: str
    severity: str
    evidence: str
    suggestion: str

    def to_dict(self) -> dict:
        return {
            "clause_index": self.clause_index,
            "location": self.location,
            "rule_code": self.rule_code,
            "rule_name": self.rule_name,
            "severity": self.severity,
            "severity_cn": SEVERITY_CN[self.severity],
            "evidence": self.evidence,
            "suggestion": self.suggestion,
        }


class RiskRuleEngine:
    """管理风险规则集，提供文本匹配入口。"""

    def __init__(self, rules: list[RiskRule | dict] | None = None) -> None:
        self.rules: list[RiskRule] = []
        self.load(DEFAULT_RULES if rules is None else rules)

    def load(self, rules: list[RiskRule | dict]) -> "RiskRuleEngine":
        """批量加载规则；dict 按 RiskRule 字段构造。"""
        for item in rules:
            self.add_rule(item)
        return self

    def add_rule(self, rule: RiskRule | dict) -> None:
        if isinstance(rule, dict):
            rule = RiskRule(**rule)
        if not isinstance(rule, RiskRule):
            raise TypeError("规则必须是 RiskRule 或 dict")
        if any(r.code == rule.code for r in self.rules):
            raise ValueError(f"规则编号重复: {rule.code}")
        self.rules.append(rule)

    def match(self, text: str) -> list[tuple[RiskRule, list[str]]]:
        """返回该文本命中的全部规则及命中关键词。"""
        found = []
        for rule in self.rules:
            ok, hits = rule.matches(text)
            if ok:
                found.append((rule, hits))
        return found


class RiskDetector:
    """逐条款运行规则集，输出风险点清单。"""

    def __init__(self, engine: RiskRuleEngine | None = None) -> None:
        self.engine = engine or RiskRuleEngine()

    def detect(self, clauses: list[Clause]) -> list[Risk]:
        risks: list[Risk] = []
        for clause in clauses:
            for rule, hits in self.engine.match(clause.text):
                evidence_word = hits[0] if hits else rule.name
                risks.append(
                    Risk(
                        clause_index=clause.index,
                        location=f"第{clause.index}条「{clause.title or '正文'}」",
                        rule_code=rule.code,
                        rule_name=rule.name,
                        severity=rule.severity,
                        evidence=ClauseParser.snippet(clause, evidence_word),
                        suggestion=rule.suggestion,
                    )
                )
        return risks


class SeverityScorer:
    """汇总风险点，计算合同整体风险分（0-100）与等级。"""

    def score(self, risks: list[Risk], clause_count: int) -> dict:
        raw = sum(SEVERITY_WEIGHT[r.severity] for r in risks)
        # 以「每条 10 分」为满标尺做归一化，条款很少时至少按 20 分计。
        denominator = max(20, clause_count * 10)
        score = min(100, round(raw * 100 / denominator))
        if score >= 70:
            level = "高风险"
        elif score >= 40:
            level = "中风险"
        elif score >= 15:
            level = "低风险"
        else:
            level = "可控"
        counts = {sev: sum(1 for r in risks if r.severity == sev) for sev in SEVERITY_WEIGHT}
        return {
            "raw": raw,
            "score": score,
            "level": level,
            "counts": counts,
            "clause_count": clause_count,
        }


# 标准合同应覆盖的基础条款清单：名称 -> 识别关键词。
STANDARD_CHECKLIST: dict[str, list[str]] = {
    "保密义务": ["保密", "商业秘密"],
    "不可抗力": ["不可抗力"],
    "争议解决": ["争议", "仲裁", "诉讼"],
    "解除与终止": ["解除", "终止"],
    "通知与送达": ["送达", "通知与送达"],
    "知识产权": ["知识产权", "著作权"],
}


@dataclass
class MissingClause:
    """对照标准清单发现的缺失条款。"""

    name: str
    keywords: list[str]
    suggestion: str = ""

    def to_dict(self) -> dict:
        return {"name": self.name, "keywords": self.keywords, "suggestion": self.suggestion}


class MissingClauseChecker:
    """检查合同是否缺少常见必备条款。"""

    def __init__(self, checklist: dict[str, list[str]] | None = None) -> None:
        self.checklist = checklist or STANDARD_CHECKLIST

    def check(self, document: str) -> list[MissingClause]:
        missing = []
        for name, keywords in self.checklist.items():
            if not any(k in document for k in keywords):
                missing.append(
                    MissingClause(
                        name=name,
                        keywords=keywords,
                        suggestion=f"建议补充「{name}」条款，明确双方权利与操作细则。",
                    )
                )
        return missing
