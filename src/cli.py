"""CLI 演示入口：一份含多处风险的模拟劳动合同，跑完整审查流程。

用法：
  python -m src.cli demo     # 切分 -> 检测 -> 评分 -> 缺失检查 -> 报告
  python -m src.cli rules    # 打印内置风险规则集
"""

from __future__ import annotations

import sys
from pathlib import Path

from .parser import ClauseParser
from .review import ReviewReport
from .rules import RiskRuleEngine, SeverityScorer

REPORT_PATH = Path(__file__).resolve().parent.parent / "reports" / "review.json"


SAMPLE_CONTRACT = """劳动合同（模拟样本，仅用于演示）
甲方：某某科技有限公司    乙方：张三

第一条 合同期限
本合同期限三年，期满后自动续约三年，无需另行通知。

第二条 工作内容与地点
甲方有权根据经营需要单方调整乙方岗位及薪酬。

第三条 劳动报酬
乙方月工资人民币 15000 元，于每月 15 日发放。

第四条 解除与终止
甲方有权单方解除劳动合同，无需提前通知，亦不支付经济补偿。

第五条 违约责任
乙方若提前离职，应向甲方支付违约金 5 倍月工资。

第六条 责任承担
因乙方原因造成损失的，乙方承担一切损失并负无限责任。

第七条 争议处理
因本合同发生争议，提交甲方所在地法院管辖，乙方放弃诉讼权利。

第八条 保密
乙方应对甲方的商业秘密及技术信息承担保密义务。
"""


def demo() -> None:
    """演示完整审查链路，并输出结构化报告。"""
    print("=" * 60)
    print("合同风险条款审查助手 - 核心流程演示")
    print("=" * 60)

    # 1) 条款切分
    print("\n[1] 条款切分：ClauseParser")
    clauses = ClauseParser().parse(SAMPLE_CONTRACT)
    print(f"  识别条款数：{len(clauses)}")
    for clause in clauses:
        title = clause.title or "（无标题）"
        print(f"  {clause.number:<6} {title:<10} 正文 {len(clause.body)} 字  偏移 {clause.start}-{clause.end}")

    # 2) 风险检测
    print("\n[2] 风险检测：RiskRuleEngine + RiskDetector")
    engine = RiskRuleEngine()
    print(f"  已加载规则：{len(engine.rules)} 条")
    report = ReviewReport.from_text(SAMPLE_CONTRACT, engine=engine)
    for risk in report.risks:
        level = {"high": "高", "medium": "中", "low": "低"}[risk.severity]
        print(f"  [{level}] {risk.rule_code} {risk.rule_name:<8} @ {risk.location}")
        print(f"         证据：{risk.evidence}")

    # 3) 整体评分
    print("\n[3] 整体评分：SeverityScorer")
    score = report.score
    print(f"  原始加权分：{score['raw']}  归一化评分：{score['score']}/100  等级：{score['level']}")
    print(f"  高/中/低风险数：{score['counts']['high']}/{score['counts']['medium']}/{score['counts']['low']}")

    # 4) 缺失条款
    print("\n[4] 缺失条款检查：MissingClauseChecker")
    print(f"  对照标准清单，缺失 {len(report.missing)} 项：")
    for item in report.missing:
        print(f"  - {item.name}（关键词：{'/'.join(item.keywords)}）")

    # 5) 生成报告
    print("\n[5] 生成结构化报告：ReviewReport")
    print(report.to_text())
    saved = report.save(REPORT_PATH)
    print(f"\nJSON 报告已写入：{saved}")


def show_rules() -> None:
    """打印内置规则集，便于业务方按格式扩展。"""
    print("内置风险规则集：")
    for rule in RiskRuleEngine().rules:
        print(f"  {rule.code} {rule.name} [{rule.severity}] 关键词={rule.keywords}")
        print(f"     建议：{rule.suggestion}")


def main() -> None:
    cmd = sys.argv[1] if len(sys.argv) > 1 else "demo"
    if cmd == "demo":
        demo()
    elif cmd == "rules":
        show_rules()
    else:
        print(__doc__)


if __name__ == "__main__":
    main()
