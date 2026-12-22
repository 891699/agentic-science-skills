# 科研数据可视化报告

## 1. 输入与设计

- 数据文件：`measurements.csv`（75 行，4 列）
- 设计：multi-group；分组列 = group；目标列 = 无
- 缺失：{"sample_id": 0, "group": 0, "activity": 1, "weight": 1}；重复行：0（有 id 列时删除 1 行）

## 2. 图表选型

- 图型：**box_strip**
- 理由：multi-group design with a categorical grouping column and numeric outcomes: show the full distribution per group, not only a summary bar
- 未采用：
  - bar with only the mean：hides the spread and the sample size; a bar length is read as a ratio and a truncated axis exaggerates it
  - pie chart：the groups are not a composition of one whole
  - line chart：the group levels have no order

## 3. 图件

- `figures/fig1_activity.png`（300 dpi）、`.pdf`、`.svg`
- `figures/fig2_weight.png`（300 dpi）、`.pdf`、`.svg`
- `figures/fig3_panel_group.png`（300 dpi）、`.pdf`、`.svg`

## 4. 图注

### fig1_activity

**按 group 分组的 activity 分布**（单位 nmol/min）。箱体为四分位距（Q1–Q3），中位线为中位数，须为 1.5×IQR，点表示每个观测（均匀抖动以免重叠）；Control n=25，HighDose n=24，LowDose n=25。ANOVA，p = 0.0448，Holm 校正后 p = 0.0895，η² = 0.084。图中显著性括号来自 Holm 校正的成对 Welch t 检验（Control vs LowDose: p_holm = 0.002581）。数据来源：measurements.csv。

### fig2_weight

**按 group 分组的 weight 分布**（单位 mg）。箱体为四分位距（Q1–Q3），中位线为中位数，须为 1.5×IQR，点表示每个观测（均匀抖动以免重叠）；Control n=25，HighDose n=24，LowDose n=25。ANOVA，p = 0.3255，Holm 校正后 p = 0.3255，η² = 0.031。数据来源：measurements.csv。

### fig3_panel_group

**多面板图**：(A) activity（nmol/min），Control n=25，HighDose n=24，LowDose n=25，ANOVA，p = 0.0448；(B) weight（mg），Control n=25，HighDose n=24，LowDose n=25，ANOVA，p = 0.3255。每个面板的箱体为四分位距（Q1–Q3），须为 1.5×IQR，点为单个观测；面板字母位于每个面板左上角；数据来源：measurements.csv。


## 5. 可读性与导出规格

- 配色：Okabe–Ito（色觉障碍友好）；灰度检查：True（相近亮度对：[[1, 4, 0.011], [2, 3, 0.036], [2, 5, 0.035]]；图表同时用位置/标签/数值区分，属于冗余编码）
- 最小字号：7.0 pt；画布：单栏 3.5 in
- 导出：PNG 300 dpi + PDF（TrueType 字体嵌入，pdf.fonttype=42）+ SVG

## 6. 自检

- 结论：**pass**（38 项检查）

## 7. 限制与需要人工确认

- 删除 1 行完全重复（有 id 列时）
- 缺失值不插补；图中只绘制非缺失值
- 异常值保留并绘制，未自动剔除
- 图注中的 p 值来自本 Skill 计算的检验，方法写在图注里；未使用外部统计软件
