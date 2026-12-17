# Figure caption template

> One self-contained caption per figure. A reader who sees only the figure and this caption
> must know what is plotted, how many observations, what the marks and whiskers mean, which
> test produced the p-value, the units and the source file.

## Box + strip (group comparison)

**<Outcome> by <Group>**（单位 <unit>）。箱体为四分位距（Q1–Q3），中位线为中位数，须为
1.5×IQR，点表示每个观测（均匀抖动以免重叠）；组 n 见横轴标签。统计：<test>，p = <p>，
Holm 校正后 p = <p_holm>，η² = <eta2>，Cohen's d = <d>（95% CI <lo>–<hi>）。数据来源：<file>。

## Scatter with fit line

**<X> 与 <Y> 的散点图**（单位 <unit_x>、<unit_y>）。n = <n>；每个点为一个观测；直线为最小
二乘拟合，y = <intercept> + <slope>·x；Pearson r = <r>，p = <p>。数据来源：<file>。

## Coefficient plot

**OLS 回归系数（<target> 为因变量）**。n = <n>；点为系数估计，须为 95% 置信区间，虚线为 0。
R² = <r2>。数据来源：<file>。

## Correlation heatmap

**<k> 个数值变量的 Pearson 相关系数矩阵**。色标固定为 −1 到 1 的发散配色，单元格内标注 r 值。
数据来源：<file>。

## Histogram

**<column> 的分布**（单位 <unit>）。柱为计数，曲线为核密度估计（按柱宽缩放）；n = <n>，
中位数 = <median>。数据来源：<file>。

## Paired slope

**配对观测（<left> → <right>）**。每条线为一个配对，点为组均值；n = <n> 对。数据来源：<file>。
