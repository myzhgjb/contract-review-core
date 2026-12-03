# contract-review-core — 合同风险条款审查助手（核心功能精简实现）

> 用 Python 标准库实现合同审查的主链路：**条款切分 / 可配置风险规则 / 逐条检测 / 整体评分 / 缺失条款检查 / 结构化报告**。零第三方依赖，开箱即跑。

本项目是「GitHub 简历贡献」系列法律领域的一个工程演示项目。它把合同审查类产品中最值得学习的架构内核抽出来，做成一个人人能读懂、能运行、能改的完整实现。

## 一、它解决什么问题

业务方拿到一份合同，最费时的是「逐条找坑」和「对照清单查漏」。本项目把这两件事自动化：

| 痛点 | 本项目的解法 |
| --- | --- |
| 合同是一整段文本，难以定位到条 | `ClauseParser` 按「第X条」切分，保留标题、正文与字符偏移 |
| 风险标准散落在人脑里 | `RiskRuleEngine` 用「关键词 + 正则 + 等级 + 建议」描述规则，可热插拔 |
| 不知道哪一句触发了风险 | `RiskDetector` 输出风险点、所在条款、证据片段与修改建议 |
| 无法判断合同整体是否安全 | `SeverityScorer` 加权汇总成 0-100 分与高/中/低等级 |
| 容易漏掉必备条款 | `MissingClauseChecker` 对照标准清单找缺失 |
| 结果没法交给别人看 | `ReviewReport` 输出结构化 JSON 与可读文本报告 |

## 二、核心架构

```
  合同原文
     │
     ▼
ClauseParser  ──►  Clause(index, number, title, body, start, end)
     │
     ▼
RiskDetector  ──►  RiskRuleEngine（默认 8 条规则 / 支持 load 自定义）
     │              输出 Risk(rule_code, severity, location, evidence, suggestion)
     ▼
SeverityScorer ──►  加权分 -> 归一化 0-100 -> 风险等级
     │
     ├──► MissingClauseChecker ──► 缺失条款清单
     ▼
ReviewReport  ──►  to_text() / to_dict() / save(JSON)
```

关键设计：

- **规则与流程解耦**：`RiskRuleEngine` 只负责匹配，`RiskDetector` 只负责调度，换一套规则不需要改检测逻辑。
- **关键词 + 正则双闸门**：例如「违约金畸高」先要求出现「违约金」，再用正则确认后面跟着「5 倍 / 每日 / 百分之几」等畸高表述，减少误报。
- **可定位**：`Clause` 保存字符偏移，风险点能精确落到条款；`snippet()` 截取关键词前后 16 字作为证据。
- **保守评分**：按每条 10 分做归一化尺子，条款很少时至少按 20 分计，避免短合同被放大成满分风险。

## 三、目录结构

```
contract-review/
├── src/
│   ├── __init__.py
│   ├── parser.py     # Clause / ClauseParser 条款切分与证据截取
│   ├── rules.py      # RiskRule / RiskRuleEngine / RiskDetector / SeverityScorer / MissingClauseChecker
│   ├── review.py     # ReviewReport 门面：串联全流程并输出报告
│   └── cli.py        # 命令行演示入口 + 模拟劳动合同样本
├── tests/
│   ├── test_review.py      # 21 项单元测试
│   └── make_screenshots.py # 截图生成脚本
├── screenshots/
│   ├── 01-cli-demo.png
│   └── 02-unit-tests.png
├── reports/                # demo 生成的 JSON 报告（.gitignore 忽略）
└── README.md
```

## 四、运行过程（本人实测，Windows + Python 3.13）

### 环境要求

仅 Python 3.8+，无需 pip 安装任何包。生成截图时才需要 Pillow（可选）。

### 步骤 1：运行审查流程演示

```bash
cd contract-review
python -m src.cli demo
```

实际输出见截图 `screenshots/01-cli-demo.png`：

![CLI 演示](screenshots/01-cli-demo.png)

演示依次验证五件事：

1. **条款切分**：8 个条款全部识别，标题正确（合同期限 / 工作内容与地点 / …），字符偏移连续
2. **风险检测**：加载 8 条内置规则，命中 7 个风险点，含「单方解除权」「无限责任」「违约金畸高」
3. **整体评分**：原始加权分 47，归一化 59/100，等级「中风险」，高/中/低 = 3/3/1
4. **缺失检查**：对照标准清单，发现「不可抗力 / 通知与送达 / 知识产权」3 项缺失
5. **报告生成**：输出结构化文本报告，并把 JSON 写到 `reports/review.json`

### 步骤 2：运行单元测试

```bash
python -m unittest discover -s tests -v
```

实际输出见截图 `screenshots/02-unit-tests.png`：

![单元测试](screenshots/02-unit-tests.png)

21 项测试覆盖条款切分与偏移、标题识别、规则双闸门、自定义规则、风险检测、等级统计、缺失检查、报告序列化与异常分支，全部通过。

### 步骤 3：查看内置规则集

```bash
python -m src.cli rules
```

输出每条规则的代码、名称、风险等级、关键词与修改建议。按同样字段追加 dict 即可扩展业务专属规则：

```python
from src.rules import RiskRuleEngine

engine = RiskRuleEngine()
engine.load([{
    "code": "R99",
    "name": "数据出境",
    "keywords": ["境外服务器"],
    "severity": "high",
    "suggestion": "需完成数据出境安全评估。",
}])
```

### 步骤 4：重新生成截图（可选）

```bash
pip install pillow
python tests/make_screenshots.py
```

脚本用 `C:/Windows/Fonts/msyh.ttc` 渲染中文，并以 `stderr=subprocess.STDOUT` 捕获 unittest 输出，保证截图里的中文和测试结果与终端一致。

## 五、和真实合同审查系统的差距

这是教学向精简实现，刻意省略了：PDF/Word 解析、语义理解与大模型兜底、条款引用的跨文档比对、OCR、版本 diff、Web 服务与权限体系。保留的是最核心的设计思想——**规则可配置 + 风险可定位 + 结果可结构化**。核心代码约 500 行，适合作为理解法律科技产品的入口。

## 六、免责声明

**本项目是工程演示，不构成法律意见。** 内置规则与「标准条款清单」仅用于展示技术流程，既不完整也不针对任何具体司法辖区。真实合同审查请咨询具备资质的律师。

## 七、许可

MIT — 可自由使用、修改、商用。
