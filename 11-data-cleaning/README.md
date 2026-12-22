# 科研数据清洗与处理 · 提交说明

## 好任务

科研聚合表在进入分析前几乎都要先过一遍清洗：缺失值有的写成空格、有的写成 `-999`，
`ND`（未检出）和空白（没记录）意思完全不同；同一记录在两张表里各出现一次，只差一个
空格或大小写；单位一处写 `mg/m3` 一处写 `µg/m3`；数据质量报告的最后一页和清洗后的表
对不上。这类错误单个不难改，难的是**反复做对、并且让别人能逐字段复核**。

本题把这件事做成一个可复跑的 Skill：读入案例的数据表、数据字典、单位/QC 规则和清洗工单，
输出清洗后的表、字段级问题清单、规则表、变更日志和一份数字能被复算的质量报告。

## 好作品

**输入**（自动发现，文件名不敏感）：`case.json`、任意表格文件（CSV/TSV/TXT/XLSX）、
数据字典（CSV/JSON/Excel/Markdown）、QC 规则（JSON/Markdown）、清洗工单（Markdown）。

**调用**：

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

**流程**：

1. 识别并读取编码（UTF-8 / GB18030 / Big5 / cp1252 …），修复 mojibake、`\uXXXX`、
   全角数字与符号、不换行空格，每一步修复都进 `change_log.jsonl`；
2. 猜分隔符、表头、小数逗号；读数据字典与规则，逐字段确定类型、单位、物理范围、主键；
3. 逐单元格分类：空白 / `NA` / `-` / `--` → 未报；`ND` / `n.d.` / 未检出 → 未检出；
   `-999`、`9999` → 哨兵（缺失）；`<0.01`、`<LOD` → 限制值（保留下界与不等号）；
   数值支持 `1.234,5`、`1,234.5`、`1,2E+1`、`12.5 mg/L`、`1.2 ± 0.3`、全角数字；
4. 单位换算只做同量纲（mg/L ↔ µg/mL、mg/m3 ↔ µg/m3、K ↔ °C …），逐条记录因子并做往返校验；
   不同量纲（如 `mg/m3` ↔ `ppb`）标记为 `uncertain`，不猜；
5. 按主键去重（规则 → 字典 → id 列唯一性 → 整行），保留缺少数值更少的行，同行取更早的，
   每次删除都写进 `duplicates.csv`；
6. 生成 `cleaned.csv`、`cell_status.csv`、`issues.csv`、`field_report.json`、`rules.json`、
   `report.md`、`uncertainty.json`、`change_log.jsonl`、`run.log`、`raw/` 快照；
7. **自检**：重新读取写出的 `cleaned.csv` 与 `cell_status.csv`，复算缺失计数、去重行数、
   "缺失/无效单元格是否被填过值"，任何一个对不上就把 `self_check` 置为 `fail` 并把
   `result.json` 降级为 `partial`。

**硬性政策**（写在 `rules.json` 与 `report.md` 里）：不插补、不推断总体统计；
越界值只标记不删除；限制值保留不等号；无法换算的单位不猜；工单里的自由文本规则不自动
执行，列进"需人工确认"。

**异常处理**：空表、全列缺失、无字典/无规则（回退到推断）、未知单位、主键冲突、
行长度参差、重复表头、文件损坏（如不是真正的 xlsx）——逐项落到 `limits` 或
`uncertainty.json`，不静默处理。

## 好效果（本轮迭代）

- **逐单元格变化清单**：新增 `changes.csv`（raw → cleaned、动作 value_rewritten/unit_converted、状态、类别、单位前/后、备注），缺失/无效单元格不算“变化”，保持原文只在 `cell_status.csv` 标注；自检重读 `changes.csv` 与 `cleaned.csv` 逐格比对。
- **cell_status 语义修正**：单位换算后的单元格此前 `value` 仍是换算前的原始数值、源单位缺失；现在写入**最终值**（如 `<10`）、源单位、目标单位与运算符（`<`/`>`），raw 保留原文，逐字段核对不再产生歧义。
- **跨表主键对齐**（`cross_table.json` + `aligned.csv`）：多张表分别清洗后，同构表按行**堆叠**并标 `_source_table`、跨表重复键标 `_cross_table_duplicate`（只标记不删除）；异构表按公共主键（字典/rules 主键或 id/date/metric 命名）做**外连接**，报告 matched、每表 only_in、表内重复键、`_matched_all_tables`；无公共主键时如实写 `none`，不猜。
- **统计与图表准备度**（`readiness.json`）：每字段 n_valid、缺失分类、均值/标准差/中位数/分位/skew/峰度/IQR 异常值/常量标记、分组大小、单位；**混合单位字段按 metric 分组统计、不合并**（并给出警告与“小多图（每子组一个面板、各自 y 轴）”图型建议）；图型候选附理由与被拒图型。自检从 `cleaned.csv` 复算 n 与均值（含子组）并与 readiness 比对。
- **环境与可复现**（`environment.json`）：工具版本、Python/平台、依赖版本、确定性声明（无随机数）、输入 sha256；`raw/` 保留原始快照。
- **修复解析缺陷**：`1,2e-2` 这类**小写科学计数法**此前被误读为 `1.2` + 单位 `e-2`（进而误判 unit_incompatible）；现在只在文本不是纯数字时才拆单位，`1,2e-2` 正确解析为 0.012；示例数据中 S-012 由 uncertain 修正为 ok/0.012。
- **报告**：新增第 6–9 节（变化清单、准备度、跨表对齐、环境）；自检增加 `changes_match_cleaned`、`readiness_recomputable`、`alignment_consistent` 三项。
- **回归**：demo `status=success`、`self_check=pass`（含新 3 项）；原有边界测试（空表、全缺失、无字典、ragged、重复表头、损坏 xlsx、mojibake）结果不变；新增多表测试：同构堆叠 6 行并标记 2 个跨表重复键、异构连接 4 行（matched 2、两表各 1 个未匹配），均 `self_check=pass`。

## 好效果

- **示例（合成数据，EXAMPLE ONLY，不是正式评分结果）**：26 行输入 → 25 行（去重 1 行），
  2 次单位换算（均往返通过），2 个限制值，2 个越界值，15 个缺失单元格分成四类，2 个
  跨量纲单位标为 `uncertain`，自检 `pass`。
- **边界用例**（`tools/edge_tests.py`）：空表、全缺失、无字典无规则、参差行、重复表头、
  损坏的 xlsx、mojibake 共 7 个场景，均产出 `result.json` 且不伪造数据；损坏文件如实
  报 `failed` 并说明原因。
- **与基础 Agent 的差别**（可复核）：本 Skill 的每个数字都来自 `cell_status.csv` 的
  逐单元格记录，且报告数字与 CSV 的复算结果在 `self_check` 里核对；不插补、不把
  `ND` 当 0、不把哨兵当异常值。平台可用同一案例对比两者结果。

## 可复现性

- 输入快照：`raw/`（原样复制，带 sha256）；
- 规则：`rules.json`（实际生效的规则，逐字段）；
- 逐单元格证据：`cell_status.csv`（状态、类别、原值、命中单位、换算后单位、备注）；
- 逐条变更：`change_log.jsonl`、`conversions.csv`、`duplicates.csv`；
- 自检：`result.json.self_check`。

## 限制

- 不做统计建模/假设检验/绘图/论文写作；
- 自由文本的工单条目不会被自动执行，只在报告里列出；
- 缺失/无效值不插补（这是政策，不是遗漏）；
- 跨量纲单位（如 `mg/m3` ↔ `ppb`）需要摩尔质量或密度，本 Skill 只标记不换算。
