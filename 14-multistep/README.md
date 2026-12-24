# 多步骤数据分析 Agent · 提交说明

## 好任务

科研人员交给 Agent 的不是一道干净编程题，而是一批原始表加一句需求：导入数据、核对字段、
清洗、做统计、出图、写报告——每一步都依赖上一步的产物，任何一步口径走偏，后面的数字和
图形整体失真。现有工具在这个链条上的常见问题是：任务边界不清、输入输出不固定、过程不可
复核（只剩一个结论和一张截图）、关键证据缺失（清洗掉多少行、按什么规则筛、异常值怎么定）、
失败后无法定位或恢复。

本题要求做一个可复跑的**多步骤分析 Skill**：五段在同一环境里串通，每一步有产物和检查点，
报告正文的数字、表格与图形同源、可回算，失败能定位、能续跑。

## 好作品

**输入**（自动发现）：数据表（CSV/TSV/Excel/JSON/**SQLite**）、数据字典（单位/类型）、
规则（`group`/`target`/`outcomes`/`pairs`）、`case.json`、`task.md`。

**调用**：

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output --resume
```

**五步流水线**：

| 步骤 | 做什么 | 产物 |
|---|---|---|
| import | 发现数据/字典/规则；读最大表（含 SQLite）；类型识别；输入快照（sha256）；**字段映射表** | `field_mapping.csv`、`raw/` |
| clean | 有 id 列才删完全重复行；`NA/ND/-/-999` 记为缺失并计数；IQR 异常值标记保留；**不插补** | `cleaned.csv`、`cleaning_report.json`、`data_profile.json` |
| analyze | 按规则/列名选设计；Shapiro+Levene 决定 t/ANOVA 或 Mann-Whitney/Kruskal；效应量+CI；Holm 校正；OLS；相关 | `analysis_plan.json`、`tests.json`、`assumptions.json`、`descriptives.csv` |
| visualize | 选型（含理由与被拒图型）；箱线+散点/散点+拟合线/系数森林图/热图/直方图；300 dpi PNG+PDF+SVG；图注；元素→字段映射 | `figures/`、`caption.md`、`mapping.csv`、`figure_spec.json` |
| report | **从数字台账生成**：每个数字带来源路径加入台账并按 key 插入正文；写完再扫一遍，台账外的数字判为 unsourced | `report.md`、`numbers_ledger.csv/.json`、`report_check.json` |

**检查点与续跑**：每步写 `checkpoints/<step>.json`（输入签名 + 产物）；`--resume` 时签名
一致且产物存在则标 `cached` 跳过；某步失败 → 后续标 `skipped`，`steps.jsonl` 记录错误与
traceback 摘录，`result.json.status` 降为 `partial`（import 失败则 `failed`）。

**异常处理**：空表/损坏文件 → import 失败并说明；无字典/规则 → 推断并标 `source: inferred`；
无 CJK 字体 → 中文标签降级 ASCII 并记限制；matplotlib 缺失 → 仍输出报告与选型并记限制；
回归奇异 → 跳过回归图并继续。

**产出**：`result.json`（`case_id`、`output_contract` 字段映射、steps、report_check）、`SUMMARY.md`（一页摘要）、`manifest.json`（全部产物 sha256）、`sources_inventory.json`（数据文件与 SQLite 表清单）、
`report.md`（9 节）、`cleaned.csv`、`field_mapping.csv`、`tests.json`/`tests.csv`、
`analysis_plan.json`、`descriptives.csv`、`assumptions.json`、`figures/`、`caption.md`、
`mapping.csv`、`numbers_ledger.csv`、`report_check.json`、`steps.jsonl`、`checkpoints/`、
`data_profile.json`、`raw/`、`run.log`。

## 好效果（本轮迭代）

- **分析步升级**（与统计/可视化技能同源模块）：回归新增 **诊断**（VIF、残差正态性、Breusch–Pagan、杠杆值、Cook 距离及告警），分组设计新增 **分类结局 χ²/Fisher**；写入 `tests.json`（`group_categorical`、`regression_diagnostics`）与 `tests.csv`。
- **可视化步升级**：箱线图叠加 **Holm 成对比较括号**；2–4 个数值指标追加 **A–D 多面板图**；分类结局出 **分组计数柱状图**；均带图注与元素→字段映射行。
- **报告与数字台账**：报告新增“摘要中的分类结局比较”“分类结局 × 分组”表与“回归诊断”段；新增数字全部按来源登记进台账（`group_categorical.<outcome>.p/statistic/cramers_v`、`regression.diagnostics.*`、告警句子用 `add_from_text` 登记），`report_check` 仍为 0 unsourced。
- **验证**：demo `success`（5 步 ok，3 张图：2 箱线 + A/B 面板，63 条台账，0 unsourced）；分类结局边界（group+score+sex）`success`（箱线 + 计数柱状图，报告含分类结局表，0 unsourced）；UCI Concrete 回归 `success`（散点+系数图、回归诊断块：VIF 1.12–7.49、残差正态性 p=0.002986、BP p=9.205e-26、79 个观测超过 0.0039 阈值，149 条台账，0 unsourced）。

## 好效果

**公开数据集实跑（开发期验证，非正式案例结果）**：

| 数据 | 设计 | 五步 | 结论数字 | 报告数字溯源 |
|---|---|---|---|---|
| Iris（150 行，3 品种） | multi-group | 全部 ok | ANOVA F(2,147)=119.265，p=1.67e-31 | 台账 90 条，unsourced **0** |
| Wine（178 行，3 类，13 数值列） | multi-group | 全部 ok | ANOVA F(2,175)=135.078，p=3.3e-36 | 台账 216 条，unsourced **0** |
| Concrete（1030 行，8 特征+强度） | regression | 全部 ok | OLS R²=0.6155，F(8,1021)=204.27 | 台账 133 条，unsourced **0** |
| 合成示例（含缺失/异常值/重复行） | multi-group | 全部 ok | 76→75 行，2 张图 | 台账 51 条，报告 66 个数字，unsourced **0** |

**续跑验证**：同一输入二次运行 `--resume`，后四步全部 `cached`、首步 `ok`，状态 `success`。

**边界用例**（`tools/edge_tests.py`）：空表、全缺失列、n=2 小样本、SQLite 输入、无字典、
损坏 xlsx——除空表/损坏文件如实 `failed`+`skipped` 外均 `success`、`report_check pass`。

**与基础 Agent 的差别（可复核）**：报告每个数字在 `numbers_ledger.csv` 里有 key/value/source；
`report_check.json` 复核"报告里没有台账外的数字"；`steps.jsonl` + `checkpoints/` 记录步骤、
产物与失败；`field_mapping.csv`、`tests.json`、`figure_spec.json` 给出字段映射、检验参数与
选型理由；`mapping.csv` 把图上每个元素映射到字段。平台可用同一数据对比"给一个结论"的基线。

## 可复现性

`raw/`（sha256）、`steps.jsonl`、`checkpoints/*.json`、`analysis_plan.json`、
`tests.json`、`numbers_ledger.csv`、`report_check.json`、`environment.json`（版本、种子
20250101）、`run.log`。同一输入 → 同一签名 → 同一输出；改规则文件签名变化则相关步骤重算。

## 限制

- 仅 4 个 outcome 出图（分组设计），其余在报告里列出；
- 配对设计需 `rules.pairs`；时间轴需日期列；
- 不做因果推断、样本量规划、多重插补；
- 报告核查只验证"数字有来源"，不验证方法选择本身是否正确（方法依据写在 `tests.json` 里供人判断）。
