"""合同审查核心单元测试：切分、规则、等级、评分、缺失与报告。

运行：python -m unittest discover -s tests -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.cli import SAMPLE_CONTRACT  # noqa: E402
from src.parser import ClauseParser  # noqa: E402
from src.review import ReviewReport  # noqa: E402
from src.rules import (  # noqa: E402
    MissingClauseChecker,
    Risk,
    RiskDetector,
    RiskRule,
    RiskRuleEngine,
    SeverityScorer,
)


class TestClauseParser(unittest.TestCase):
    def setUp(self):
        self.clauses = ClauseParser().parse(SAMPLE_CONTRACT)

    def test_split_count(self):
        self.assertEqual(len(self.clauses), 8)

    def test_number_and_title(self):
        self.assertEqual(self.clauses[0].number, "第一条")
        self.assertEqual(self.clauses[0].title, "合同期限")
        self.assertIn("自动续约", self.clauses[0].body)

    def test_positions_are_ordered(self):
        self.assertTrue(all(a.end <= b.start for a, b in zip(self.clauses, self.clauses[1:])))
        self.assertEqual(self.clauses[0].start, SAMPLE_CONTRACT.index("第一条"))

    def test_preamble_captured(self):
        parser = ClauseParser()
        parser.parse(SAMPLE_CONTRACT)
        self.assertIn("劳动合同（模拟样本", parser.preamble)

    def test_empty_text(self):
        self.assertEqual(ClauseParser().parse("没有条款的纯文本"), [])


class TestRiskRules(unittest.TestCase):
    def test_default_rules_loaded(self):
        self.assertTrue(len(RiskRuleEngine().rules) >= 8)

    def test_match_all_keywords(self):
        rule = RiskRule("T1", "测试", ["甲", "乙"], "low", "建议", match_all=True)
        self.assertTrue(rule.matches("甲乙都存在")[0])
        self.assertFalse(rule.matches("只有甲")[0])

    def test_regex_pattern_gate(self):
        rule = RiskRule("T2", "测试", ["违约金"], "high", "建议", pattern=r"违约金.{0,10}[3-9]\s*倍")
        self.assertTrue(rule.matches("违约金 5 倍月工资")[0])
        self.assertFalse(rule.matches("违约金按实际损失计算")[0])

    def test_custom_rule_loading(self):
        engine = RiskRuleEngine()
        engine.load([{"code": "R99", "name": "自定义", "keywords": ["特殊条款"], "severity": "low", "suggestion": "改"}])
        self.assertTrue(any(r.code == "R99" for r in engine.rules))
        with self.assertRaises(ValueError):
            engine.add_rule({"code": "R99", "name": "重复", "keywords": ["x"], "severity": "low", "suggestion": "改"})

    def test_invalid_severity(self):
        with self.assertRaises(ValueError):
            RiskRule("T3", "测试", ["x"], "fatal", "建议")


class TestDetection(unittest.TestCase):
    def setUp(self):
        self.clauses = ClauseParser().parse(SAMPLE_CONTRACT)
        self.risks = RiskDetector().detect(self.clauses)

    def test_detect_multiple_risks(self):
        self.assertGreaterEqual(len(self.risks), 6)
        codes = {r.rule_code for r in self.risks}
        self.assertTrue({"R01", "R02", "R03", "R05"}.issubset(codes))

    def test_risk_has_location_and_evidence(self):
        first = self.risks[0]
        self.assertIn("第", first.location)
        self.assertTrue(first.evidence)
        self.assertTrue(first.suggestion)

    def test_clean_clause_has_no_risk(self):
        text = "第一条 工资\n乙方月工资为人民币 10000 元，按月发放。"
        self.assertEqual(RiskDetector().detect(ClauseParser().parse(text)), [])


class TestScoring(unittest.TestCase):
    def test_score_levels(self):
        scorer = SeverityScorer()
        high = [Risk(1, "x", "R", "x", "high", "e", "s") for _ in range(10)]
        self.assertEqual(scorer.score(high, 10)["level"], "高风险")
        self.assertEqual(scorer.score(high, 10)["score"], 100)
        self.assertEqual(scorer.score([], 10)["level"], "可控")

    def test_score_counts(self):
        risks = [
            Risk(1, "x", "R1", "x", "high", "e", "s"),
            Risk(2, "x", "R2", "x", "medium", "e", "s"),
        ]
        result = SeverityScorer().score(risks, 8)
        self.assertEqual(result["counts"], {"high": 1, "medium": 1, "low": 0})
        self.assertEqual(result["raw"], 15)


class TestMissingChecker(unittest.TestCase):
    def test_missing_detected(self):
        missing = MissingClauseChecker().check(SAMPLE_CONTRACT)
        names = {m.name for m in missing}
        self.assertIn("不可抗力", names)
        self.assertIn("通知与送达", names)
        self.assertNotIn("保密义务", names)

    def test_custom_checklist(self):
        checker = MissingClauseChecker({"特殊条款": ["量子计算"]})
        result = checker.check(SAMPLE_CONTRACT)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[0].name, "特殊条款")


class TestReport(unittest.TestCase):
    def setUp(self):
        self.report = ReviewReport.from_text(SAMPLE_CONTRACT)

    def test_report_fields(self):
        self.assertEqual(self.report.title, "劳动合同（模拟样本，仅用于演示）")
        self.assertEqual(len(self.report.clauses), 8)
        self.assertGreater(self.report.score["score"], 0)

    def test_to_dict_serializable(self):
        import json

        data = self.report.to_dict()
        self.assertEqual(data["clause_count"], 8)
        self.assertGreater(len(json.loads(json.dumps(data, ensure_ascii=False))["risks"]), 0)

    def test_to_text_sections(self):
        text = self.report.to_text()
        for section in ("风险清单", "缺失条款", "整体评分", "不构成法律意见"):
            self.assertIn(section, text)

    def test_no_clause_raises(self):
        with self.assertRaises(ValueError):
            ReviewReport.from_text("这是一段没有条款编号的文字。")


if __name__ == "__main__":
    unittest.main()
