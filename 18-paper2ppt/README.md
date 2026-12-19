# 论文转学术 PPT · 提交说明

## 好任务

论文是连续叙述，学术 PPT 是页级表达：一页一个主张，主张背后要挂着论文里的某张图、某张表或
某段结论，还要在给定模板里排得下、讲得通、打开就能放映。这条转换链最容易出错的不是"生成不了
幻灯片"，而是：把摘要和段落按顺序贴进页面、主线丢失；图表编号与引用错位；示意图当实验数据；
长句塞进文本框溢出或被缩成看不清的字号；模板的标题/页脚/配色被覆盖；备注要么缺失、要么把
页面文字重复一遍；换机器打开字体崩坏。真正值得做的是把"**论文主线 → 页级主张 → 图表证据 →
讲解备注 → 模板化可编辑产物**"变成可复核、可复跑的一条链。

## 好作品

**调用**：

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

内部三步（`run_case.py` 会依次调用）：

| 脚本 | 作用 |
|---|---|
| `extract_paper.py` | 读 PDF（PyMuPDF）/DOCX/MD/TXT：逐页文本、章节、**图/表题注**（含页码）→ `paper.json`、`paper.md` |
| **`extract_figures.py`（新增）** | **从 PDF 自动裁图**：按题注定位图区（嵌入栅格图用 image bbox；矢量图用题注前文本块到题注之间的带状区），300 dpi 渲染到 `figures/`，`figures.json` 记录标签/页码/bbox/方式/路径；非 PDF 输入不伪造裁图 |
| **`make_plan.py`（新增）** | **无 `slide_plan.json` 时自动起草**：每节一页——标题取该节首句、要点取后续句（逐字前缀）、证据为逐字页引文、该页图自动附上；结尾页用结论末句；写 `slide_plan.auto.json`，并在 `result.json` 标注 `plan.auto: true` 与 limits 提示 |
| `build_deck.py` | 读 `slide_plan.json` + 模板 PPTX：**沿用模板布局/占位符/主题**，标题与正文写入占位符（自动适配字号），图片放进第二个内容占位符（没有就缩窄正文区并排）或标题下；图为嵌入图片保持比例、支持 `crop`；**不改幻灯片尺寸、不设字体名/颜色**；讲稿写入备注页；超出 `max_slides` 的页不建并报告 |
| `verify_deck.py` | 逐页核对：页数 ≤ 上限、标题存在、**证据可解析**（页引文在对应页文本中；图/表标签在提取到的题注里）、**页上数字都能在论文中找到**、**备注非空且不是正文重复**；输出 `evidence_map.json`、`validation.json`、`report.md`；有 `soffice` 时导出 PDF+逐页 PNG，没有就如实记 limits |

**计划格式**（`slide_plan.json`，见 `templates/slide_plan.schema.json`）：`deck{title,language,
max_slides,file_name}` + `slides[{layout,title,subtitle,bullets,figure{path,label,crop},notes,
evidence[{type:text|figure|table,page,quote,label}]}]`。规范写在 `SKILL.md` 与
`references/slide-plan.md`：一页一个主张、每页必须有证据、数字逐字抄自论文、备注讲过渡与
被问到时补充证据、只写要求的语言。

**产出**：`deck.pptx`（可编辑，模板主题保留）、`paper.json/paper.md`、`evidence_map.json`、
`validation.json`、`speaker_notes.md`、`report.md`、`render/`（有渲染器时）、`result.json`
（`case_id`、`output_contract` 字段映射、限制）。

**异常处理**：找不到论文 → failed；没有 `slide_plan.json` → 先提取并生成可填写的
`slide_plan.template.json`（不冒充完成）；无模板 → 用 python-pptx 默认模板并报告；证据无法
解析/数字不在论文中/备注缺失或复制正文 → 逐条列失败；缺图 → 该页无图并在 build 记录中标
`figure:false`；页数超限 → 截断并报告 `truncated`；无 LibreOffice → 不声称有预览并记入 limits；
扫描版 PDF 无文本层 → 记录提取为空，提示先 OCR。

## 好效果（本轮迭代）

- **自动裁图**：合成 PDF 中 Figure 1 以 image bbox 定位并 300 dpi 裁出 `figures/figure_1.png`；`figures.json` 记录 label/page/bbox/method；非 PDF 输入时写明 no PDF available、不再从伪文本页取图。
- **自动计划**：仅给论文（无 plan）时自动生成 7 页计划并建稿：每页有逐字引文证据、第 2 页自动挂上 Figure 1，`validation.ok = true`、`slides = 7`，结果标注 `plan.auto: true` 并在 limits 提示需人工复核主张。
- **引文匹配更稳**：大小写、连字（ﬁ/ﬂ）、软连字符与换行连字符归一化后再比对，减少提取噪声导致的误判。
- **回归**：带 plan 的 4 页演示仍 `validation.ok = true`；PDF 优先于 md 被选为论文来源（此前 md 会被当作文本页导致裁图错误）。

## 好效果（初版）


**实际做过的验证（合成样例，非正式测试结果）**：

| 验证 | 结果 |
|---|---|
| 2 页合成论文（摘要/方法/结果/讨论/结论，含 Figure 1、Table 1 题注） | 提取到 2 页、7 个章节、Figure 1（p.1）、Table 1（p.2）、198 词 |
| 4 页 slide_plan（标题页 / Gap / 关键结果带图 / 机理与限制） | 在默认模板上建成 4 页：标题写入标题占位符、正文写入内容占位符、第 3 页嵌入图片（1 张）、4 页均有备注 |
| 证据与数字核对 | `validation.ok = true`：全部证据解析成功（引文命中页面文本，图/表标签命中题注）；页上数字（312、2、91、500、0.2、418、12）均在论文中找到；备注非空且非正文重复；4 ≤ 10 页 |
| 无渲染器环境 | 不再声称预览，`limits` 记录 "LibreOffice not installed; PDF/PNG preview not produced"；源文件仍可编辑 |
| 边界（缺图/超页/无 evidence 等路径） | 在 `references/failure-modes.md` 逐项写明行为；代码中对应分支（截断、无图、证据未解析、备注缺失）均落到 validation 失败或 limits |

**与基础 Agent 的差别（可复核）**：本 Skill 的"页级证据映射"是可验证的——`evidence_map.json`
逐页记录标题、图片数、备注长度、证据解析结果（页码 + 引文 / 图注 / 表注）与未知数字；
`validation.json` 给出 `all_evidence_resolved`、`all_numbers_in_paper`、`all_notes_present`；
模板主题不被覆盖（不设字体名/颜色、不改尺寸）；渲染有则出 PDF/PNG、没有就在 limits 里说明。
基础 Agent 往往按段落切页，无法逐页出示证据解析结果。

## 限制

- 提取是正则式：无文本层的扫描 PDF 需先 OCR；公式/图号格式特殊的论文题注可能漏检；
- 不会自动从 PDF 裁图：`figure.path` 需由 Agent 依据页面渲染提供图片（环境有 PDF 渲染工具
  时可自行截取页面或图表区域后写入计划）；
- 不翻译：幻灯片文字使用论文原词（或案例给出的术语表）；
- 校验只证明"引文存在、数字一致、备注存在"，不评价"主张是否为好的科学概括"；
- 字体覆盖/换机排版最终依赖模板与渲染器（有 `soffice` 时提供 PDF/PNG 预览来人工确认）。

## 可复现性

`paper.json` 保存逐页提取结果，`slide_plan.json` 保存页级计划，`evidence_map.json` /
`validation.json` 保存逐条核对结果，`build_report.json` 记录每页建法（布局、要点数、是否
有图），`speaker_notes.md` 汇总讲稿，`run.log` 记录每步命令与输出；同一输入重跑得到同一
PPTX 与同一核对结果。
