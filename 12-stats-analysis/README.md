# 统计分析与结果解读 · 提交说明

## 好任务

科研人员拿到一张表，问题很具体：两组之间有没有差异，差异有多大，这个结论有多确定，
能不能写进报告。现有工具几分钟就能吐出一串数字，问题出在数字之外：缺失值被当成 0 参与
计算，或整行删除却不说删了多少；异常值没识别就进了均值；三组数据被塞进两样本 t 检验；
正态性和方差齐性从未检验；报告只有 p 值，没有效应量和置信区间；多重比较没校正；
p=0.04 被写成"证明有效"。

本题要求把一个可复跑的统计分析 Skill 做出来：**先看数据，再选方法，同时给出估计、区间、
效应量和证据，并说清楚这个结论能说到哪里**。

## 好作品

**输入**（自动发现）：数据表（CSV/TSV/Excel/JSON/**SQLite**）、数据字典（可选）、
分析规则（`group`/`target`/`outcomes`/`pairs`，JSON 或 Markdown 工单）、`case.json`。

**调用**：

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

**流程**：

1. 读表与类型识别（数值/分类/二值/id；字典可覆盖推断；1/2/3 这类整数编码识别为标签）；
2. 数据质量剖面：缺失（含 `NA`/`ND`/`-`/`-999` 哨兵、数值列里的非数值）、完全重复行、
   IQR 与 z>3 异常值——**不插补**，异常值标记并保留；
3. 自动选择设计：two-group / multi-group / paired / regression / correlation / descriptive，
   并把"为什么选它"写进 `analysis_plan.json`；
4. **先做假设检验**：每组 Shapiro-Wilk、Levene（Brown-Forsythe）；
5. 按"数据 + 设计"选方法：正态且方差齐 → Student t；方差不齐或两组都够大 → Welch t；
   非正态且小样本 → Mann-Whitney U；三组 → ANOVA / Kruskal-Wallis，显著后做事后两两比较；
   配对 → 配对 t 与 Wilcoxon；分类 → χ²/Fisher；相关 → Pearson 与 Spearman；回归 → OLS；
6. 效应量 + 区间：Cohen's d / Hedges' g（自助法 CI，固定种子）、rank-biserial r、η²/ω²、
   ε²、Cramér's V、配对 d、Pearson r（Fisher z）；
7. **Holm 校正**多重比较，原始 p 与校正 p 并列报告；
8. 结果解读：每组均值 → 差值（带单位）→ 区间 → 效应量及其区间 → 统计量、df、精确 p →
   方法依据 → 注意事项；不写"证明"；
9. **自检**：从原始表重新计算描述统计、检查 p ∈ [0,1]、区间是否包含估计值、Holm ≥ 原始 p、
   每个检验的 n 是否与数据一致；任一项不过就把 `result.json` 降级为 `partial`。

**产出**：`result.json`（含 `case_id` 与全部 `output_contract` 字段）、`report.md`、
`descriptives.csv`、`tests.csv`/`tests.json`、`assumptions.json`、`analysis_plan.json`、
`data_profile.json`、`interpretation.md`、`cleaned.csv`、`figures/`、`environment.json`、
`run.log`、`raw/` 快照。

**异常处理**：空表/无表 → `failed` 并说明；某组 n<2 → 不检验并给出原因；组内方差为零 →
报告统计量不可定义并改秩检验；缺失 90% → 用剩余数据并给出有效 n 与警示；正态性无法检验
（n<3）→ 标注；SQLite 打不开/无表 → 记录失败；无字典/规则 → 推断类型并标 `source: inferred`。

## 好效果（第二轮迭代：回归诊断、分类结局与显著性标注）

- **回归诊断**（`regression.diagnostics`，写入 `tests.json.regression_diagnostics`）：VIF（逐个预测变量对其余变量回归的 R² 反推，>5 告警）、残差 Shapiro/D'Agostino 正态性、Breusch–Pagan（残差平方对预测变量回归，LM=n·R²，χ² 检验，df=k）、杠杆值（max/mean/超过 2k/n 的个数）与 Cook 距离（max、超过 4/n 的个数、阈值）；诊断提示写入解读与报告，并在自检中核对残差均值≈0、VIF≥1、Cook 阈值=4/n。Concrete 数据实测：VIF 最高 7.49（告警）、残差正态性 p≈0.003、BP p≈9e-26、79/1030 超过 4/n（按设计报告计数而非裁决）。
- **分组 × 分类结局检验**：分组设计里除分组列外的分类变量（2–12 水平）做 χ²（稀疏 2×2 用 Fisher），写入 `group_categorical`、`tests.csv`/`tests.json` 与解读（含 Cramér's V）；演示的 `sex` 列由 χ² p=1.000、V=0.000 呈现。
- **显著性括号与面板**：箱线图叠加 **Holm 校正成对比较括号**（p_holm<0.05；* ** ***，p≥0.001 时标 p 值），图注逐对列 p_holm；2–4 个数值指标另出 **A–D 多面板图**；分类结局出分组计数柱状图；图件按序编号。demo 现为 4 张图：score 箱线（带括号）、age 箱线、A/B 面板、sex 柱状图。
- **自检扩展**：新增 `diagnostics:residual_mean`、`diagnostics:vif`、`diagnostics:cooks_threshold` 与 `category_test:<字段>` 检查。
- **验证**：demo `success`、`self_check pass`（14 项）；UCI Iris 5 图 / 22 检查、Wine 5 图 / 31 检查均 `success`；Concrete 回归 `success`（VIF/BP/正态性/Cook 诊断齐全）；先前第二轮图表与敏感性/缺失分析保持通过。

## 好效果（本轮迭代）

- **成图升级**：由“一张简单 PNG”升级为按设计选型的**图表**（分组→箱线+散点；回归→散点+OLS 线与系数森林图 95% CI；多数值列→相关热图格内标 r；配对→斜率图；其他→直方图+密度），同时导出 **PNG 300 dpi + PDF + SVG**，附**自包含图注**（n、箱体/须定义、检验+p+效应量、单位、来源），`figure_spec.json` 写明选型理由与被拒图型，`mapping.csv` 给出元素→字段→变换；Okabe–Ito 配色 + 冗余编码，灰度可读。
- **异常值敏感性分析**（`sensitivity.json`）：对每个有 IQR 标记的指标，把该指标的异常观测视为缺失后重算主检验，报告 p 变化与结论是否一致（主分析保留全部观测，不静默剔除）。合成样例：score 剔除 1 个观测后 p 0.0001→<0.0001，结论一致；age 剔除 3 个后 p 0.647→0.545，结论一致。
- **缺失分析**（`missingness.json`）：各列缺失计数/比例，以及按组的缺失率与组间缺失率卡方检验，防止差异脱落被掩盖。
- **自检扩展**（11 项，demo）：除原有复算外，新增图件文件存在性、图中每个组的 n/均值与原始表复算一致；UCI 回归/分组数据回归测试通过（Iris 21 项、Wine 30 项、Concrete 12 项检查，`self_check pass`）。
- 报告新增“图表 / 异常值敏感性分析 / 缺失分析”三节；`result.json` 增加 `figures`、`figure_spec`、`sensitivity`、`missingness` 及 `output_contract` 顶层字段。

## 好效果

**与公开参考值核对（开发期验证，不是正式案例结果）**：

| 数据 | 检验 | 本 Skill 输出 | 公开参考 |
|---|---|---|---|
| Iris | 萼片长度按品种 ANOVA | F(2,147) = **119.265**，p = 1.67e-31 | 119.26 |
| Iris | 整体均值 | 5.843 / 3.054 / 3.759 / 1.199 | 同 |
| Wine | 酒精度按类别 ANOVA | F(2,175) = **135.078**，p = 3.3e-36 | 135.08 |
| Wine | 组均值 | 13.745 / 12.279 / 13.154 | 同 |
| Concrete | 8 特征 OLS，n = 1030 | **R² = 0.6155**，F(8,1021) = 204.27 | R² ≈ 0.6155 |
| Concrete | 系数 | cement 0.1198，slag 0.1038，fly ash 0.0879 | 同 |

**边界用例**（`tools/edge_tests.py`，7 种）：小样本（n=2/组）、零方差、高缺失（>80%）、
无字典无规则、非正态小样本（应选 Mann-Whitney——确实选了）、SQLite 输入、空表——全部产出
结果或如实 `failed`，自检全部 `pass`。

**与基础 Agent 的差别（可复核）**：每个检验旁边写明方法依据与 Shapiro/Levene 的 p 值；
每个比较同时给差值、区间、效应量、p 与校正 p；缺失不插补、异常值不自动删除；报告数字由
`self_check` 从原始表复算。平台可对同一数据对比"仅报 p 值"的基线与本 Skill 的输出。

## 可复现性

输入快照 `raw/`（sha256）、规则与设计 `analysis_plan.json`、假设检验 `assumptions.json`、
每个检验的完整参数 `tests.json`、环境与种子 `environment.json`（Python/numpy/scipy 版本、
bootstrap 种子 20250101）、步骤日志 `run.log`。

## 限制

- 不做因果推断，不做样本量/功效计算，不做多重插补；
- 配对设计需要 `rules.pairs` 指明列对，不自动猜；
- 效应量自助法区间为百分位区间（固定种子），非精确区间；
- 高维表只做数值变量间的相关矩阵（Holm 校正），不逐个建模；
- 图形在 matplotlib 可用时生成，不影响任何数字。
