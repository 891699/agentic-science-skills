# 科研绘图 · G04 文字修正与中英双语排版 · 提交说明

## 好任务

科研图里的短标签经常带着拼写错误、单位不规范或科学符号缺失；把标签换长、或做成中英双语
版本时，又容易拥挤、压住图形、字号失衡。人工改图既慢又容易漏，直接让生图模型重画则文字
不可控（拼错、单位错、语言串台）。真正需要的是：**按给定正确文字逐字修正标签，并在原标签
框内完成换行/堆叠/字号自适应，同时保证非目标图形与关系一个像素都不动。**

## 好作品

**输入**：原图（PNG/JPG/SVG）、标签表（原文字、准确替换文字或 zh/en、bbox、对齐方式）、
术语对照表、字体要求、目标语言版本（`zh` / `en` / `bilingual`）。

**调用**：

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output --language bilingual
```

**流程**：

1. `case_io.py` 读 case.json / 标签表 / 术语表 / 语言 / 字体要求（自动发现 `labels.json`、
   `*.csv`、`case.json.labels` 等）；
2. **文字解析**：新文字逐字取自案例；`new` 或 `zh`+`en`；缺另一种语言时查术语表；
   术语表也没有 → 标 `unresolved`，**不翻译、不编造**；
3. **语言版本严格**：`zh` 只出中文，`en` 只出英文（中文提问不会把英文图改成中文），
   `bilingual` 中文在上、英文在下，只产出被要求的版本；
4. **排版**：每个标签在**原标签框**内做贪心换行（中文按字、英文按词），从字号阶梯
   （上限到下限 8 px）找能放下的最大字号；对齐方式沿用原标签；文字颜色取自原标签；
5. **栅格编辑**：先估算背景色/文字色，**先擦除所有目标框再统一绘制**（相邻框不会互相裁剪），
   最后逐像素比对确认**框外改动为 0**；
6. **SVG 编辑**：按原文字（或 id）找到 `<text>`，替换内容；双语用 `<tspan>` 堆叠，
   元素数量与文字节点数前后一致；
7. **核对与校验**：`label_check.json`（每标签：原文字、新文字、语言、行数、字号、适配、
   状态）、`validation.json`（edited/unresolved、语言检查、适配、内容保持、字体）、
   `report.md`、`result.json`（`case_id` + `output_contract` 字段映射）。

**生图模型规则**：若运行环境提供图像工具，**只用于插图**，不用于写文字——模型容易拼错
科学标签与单位；文字一律由本 Skill 按给定替换文字绘制。若某区域必须生成，文字仍以矢量
文本叠加，并在 `limits` 记录生成区域。

**异常处理**：缺 bbox / 缺替换文字 / 双语缺一种语言且术语表无对应 → `unresolved` 并写明
原因（结果 `partial`）；无 CJK 字体 → 用拉丁字体并记录限制、语言检查标出问题；最低字号仍
放不下 → `fit: false`；SVG 中找不到原文字 → `unresolved`；PDF → 记录限制不直接编辑。

## 好效果

**实际做过的验证（合成样例，非正式测试结果）**：

| 验证 | 结果 |
|---|---|
| PNG 图两个标签（"Urin sample"、"Concentration (mg/ml)"），要求双语 | 改为「尿液样本 / Urine sample」「浓度 (mg/mL) / Concentration (mg/mL)」，各自在原子框内换成两行；**框外像素改动 0**；两标签均 `edited`、`language_ok`、`fit` 通过 |
| 同一图的 SVG 版本 | 按原文字匹配 `<text>` 并改写，双语用 `<tspan>`；元素数与文字节点数不变；`content_preserved: true` |
| 整体校验 | `validation.ok = true`，`all_fit = true`，`2/2` 编辑成功 |

**与基础 Agent 的差别（可复核）**：本 Skill 的"改字"是**可验证**的——`label_check.json` 逐条
列出原/新文字、语言、行数、字号与状态；`validation.json` 证明语言版本正确、排版放得下、
非目标区域未被改动；`labels.json` + 术语表是可复用的配置。基础 Agent 往往整图重画或只给
建议，无法保证文字逐字准确、语言版本正确、其余像素不变。

## 限制

- 栅格改字需要案例给出标签框；本 Skill 不对图片做 OCR 去猜位置；
- 背景按标签框周围的众数颜色估计，纹理/渐变背景上请为标签提供 `background` 颜色；
- SVG 只处理 `<text>` 节点，转成路径的文字无法改字（记为 unresolved）；
- 不自行翻译术语，双语文本来自案例或术语表；
- 不直接编辑 PDF；
- 字体依赖运行环境：中文/双语需要 CJK 字体（缺失时记录限制并在语言检查中标明）。

## 可复现性

`raw/`（输入快照）、`labels.json`（标签表）、`label_check.json`（核对结果）、
`validation.json`（逐项校验）、`report.md`、`result.json`、`run.log`；同一输入重跑得到同一
输出。
