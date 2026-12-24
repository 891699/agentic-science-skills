# 分析报告：从原始表到可复核结论

## 1. 摘要

输入表 `measurements.csv`：清洗后 75 行、4 列；设计 multi-group。
主要比较：**activity**（Control vs HighDose vs LowDose，ANOVA，p = 0.04477）；**weight**（Control vs HighDose vs LowDose，ANOVA，p = 0.3255）。

## 2. 字段映射

| 原始列名 | 标准名 | 类型 | 单位 | 在字典中 | 非缺失 |
|---|---|---|---|---|---|
| sample_id | sample_id | categorical | - | yes | 76 |
| group | group | categorical | - | yes | 76 |
| activity | activity | numeric | nmol/min | yes | 75 |
| weight | weight | numeric | mg | yes | 75 |

## 3. 清洗

- 行数：76 → 75（删除完全重复行 1 行；仅当存在 id 列时）
- 缺失类单元格 2 个（其中哨兵值 0 个）：**不插补**
- IQR 异常值（标记并保留）：activity: 2; weight: 1

## 4. 描述统计

| 变量 | n | 缺失 | 均值 | SD | 中位数 | 均值 95% CI |
|---|---|---|---|---|---|---|
| activity | 74 | 1 | 11.4 | 3.709 | 10.75 | [10.54, 12.26] |
| weight | 74 | 1 | 70.97 | 5.328 | 71.1 | [69.74, 72.21] |

## 5. 统计检验

| 指标 | 比较 | 方法 | 统计量 | p | Holm p | 效应量 |
|---|---|---|---|---|---|---|
| activity | Control vs HighDose vs LowDose | ANOVA | 3.246 | 0.04477 | 0.08954 | d = n/a |
| weight | Control vs HighDose vs LowDose | ANOVA | 1.14 | 0.3255 | 0.3255 | d = n/a |

## 6. 图

- `figures/fig1_activity.png`（300 dpi）、`.pdf`、`.svg`
- `figures/fig2_weight.png`（300 dpi）、`.pdf`、`.svg`
- `figures/fig3_panel_group.png`（300 dpi）、`.pdf`、`.svg`

## 7. 图注

**fig1_activity**：**按 group 分组的 activity 分布**（单位 nmol/min）。箱体为四分位距（Q1–Q3），中位线为中位数，须为 1.5×IQR，点表示每个观测（均匀抖动以免重叠）；Control n=25，HighDose n=24，LowDose n=25。ANOVA，p = 0.0448，Holm 校正后 p = 0.0895，η² = 0.084。图中显著性括号来自 Holm 校正的成对 Welch t 检验（Control vs LowDose: p_holm = 0.002581）。数据来源：measurements.csv。
**fig2_weight**：**按 group 分组的 weight 分布**（单位 mg）。箱体为四分位距（Q1–Q3），中位线为中位数，须为 1.5×IQR，点表示每个观测（均匀抖动以免重叠）；Control n=25，HighDose n=24，LowDose n=25。ANOVA，p = 0.3255，Holm 校正后 p = 0.3255，η² = 0.031。数据来源：measurements.csv。
**fig3_panel_group**：**多面板图**：(A) activity（nmol/min），Control n=25，HighDose n=24，LowDose n=25，ANOVA，p = 0.0448；(B) weight（mg），Control n=25，HighDose n=24，LowDose n=25，ANOVA，p = 0.3255。每个面板的箱体为四分位距（Q1–Q3），须为 1.5×IQR，点为单个观测；面板字母位于每个面板左上角；数据来源：measurements.csv。

## 8. 结论与不确定性

- activity 在不做多重校正时 p < 0.05，低于方向明显；需结合区间与效应量解读；weight 未发现显著组间差异（p = 0.3255）。
- 未插补缺失值；图中只绘制非缺失值
- 异常值按 IQR 标记并保留
- 相关与回归为观测数据关联，不作因果解释
- 删除 1 行完全重复记录（存在 id 列）
- p 值来自本 Skill 计算的检验；多重校正采用 Holm

## 9. 复现

- `measurements.csv` sha256 `2b59f4c409dcdeed…`
- `dictionary.csv` sha256 `3f5423bbab3a7cbc…`
- `rules.json` sha256 `aac5a0a050db5f71…`
- 环境：Python 3.14.7，numpy 2.5.3，matplotlib 3.11.2；种子 20250101
- 复算：`tests.json`、`descriptives.csv`、`numbers_ledger.csv`
