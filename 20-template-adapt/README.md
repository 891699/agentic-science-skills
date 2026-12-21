# 学术 PPT 模板与格式适配 · 提交说明

## 好任务

在"学术 PPT 模板与格式适配"场景里，科研人员要稳定完成**模板套用、版式约束、字体颜色、图表
适配和批量一致性**。现有工具的典型失败不是"生成不了 PPT"，而是：论文内容被整段粘进默认模板、
母版与版式没有真正继承；文本框溢出后把字号压到不可读；图表被拉伸变形、图号与正文错位；只修
好封面和前三页、其余页仍是旧版式；批量处理后无法验证全册一致；导出 PDF 后字体替换、图片丢失。
这些都很像"一份 PPT"，却进不了真实学术流程。真正值得做的是：**先剖析模板、按模板真实占位符
填充、用可解释的字号阶梯处理版心约束、图表等比缩放，并对整册做一致性审计与导出对照。**

## 好作品

**调用**：

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

（自动发现：论文优先 PDF、模板 pptx、`slide_plan.json` 或起始稿；可单独运行各脚本）

| 脚本 | 职责 |
|---|---|
| `template_profile.py` | **模板剖析**：幻灯片尺寸、每个 layout 的占位符（idx/类型/名称/几何英寸）、主题 major/minor 字体（latin/ea/cs）、主题色系、以及 title/content/section/picture/footer/slide_number 角色版式 |
| `extract_paper.py` | 论文 → 逐页文本/章节/图-表题注（用于证据与数字核对） |
| `deck_to_plan.py` | 起始稿 → `slide_plan.json`（文字 + 备注；图片路径需补） |
| `adapt_template.py` | **模板适配**：角色→版式映射；标题/正文写入模板**自己的占位符**（不建自由文本框）；**字号阶梯**（标题 40→20 pt、正文 28→16 pt，按字体度量换行选能放下的最大字号，最小号仍放不下则标记 overflow）；图片按内容区几何、**保持纵横比**（多图横向切分、0.12 in 间隙），有要点时内容区缩到 46%；**克隆 layout 的页脚/页码占位符**到每页（10 pt）；写入备注；超出 `max_slides` 截断并报告 |
| `verify_deck.py` | 模板审计（slideMaster/layouts/theme XML 与模板逐字节一致、尺寸一致、所用布局存在、主题字体是否安装）；逐页溢出估算、备注、**证据解析**（页引文/图注/表注）、**页上数字必须在论文中**；有 `soffice` 则渲染 PDF/PNG |
| `audit_layout.py` | **批量一致性 + 导出一致性**：标题是模板占位符且字号在阶梯上、标题/正文字号集合、自由文本框数、模板有页脚/页码时每页都在、所有形状在页面内（0.2 in 边距）、图片纵横比不变；有 `render/deck.pdf` 时核对页数、页面尺寸、每页标题文本出现、PDF 字体 |

**产出**：`deck.pptx`、`template_profile.json`、`layout_report.json`、`layout_audit.json`、
`validation.json`、`evidence_map.json`、`paper.json/md`、`report.md`、`render/`、
`result.json`（`case_id`、`output_contract` 映射、输入、限制）。

**异常处理**：无模板/无内容 → 如实记 limits；模板缺内容占位符 → 正文跳过、图片用安全区回退并
报告；最低字号仍溢出 → 标记 overflow（提示拆页）；缺图 → 跳过并在 figures 中标 `missing`；
主题字体缺失 → 校验失败列出；超页数 → 截断并报告；无 LibreOffice → 不声称预览；证据/数字不符
→ 逐条列失败。

## 好效果（本轮迭代）

- **字体搭配与回退**：从模板主题读取 latin / east-asian 字体；已安装则继承；缺失时选择已安装回退（latin: Arial→Helvetica→Liberation Sans→DejaVu Sans；CJK: Noto Sans CJK SC→Noto Sans SC→Source Han Sans SC→Microsoft YaHei→SimHei→WenQuanYi→Arial Unicode MS→DejaVu Sans），并**在 run 上显式设置**，避免渲染器偷偷替换；含中文的 run 会自动获得可用的 :ea 字体。ont_resolution 记录 requested/resolved/available/file；文本适配按字符混排测量（CJK 用 ea 字体、拉丁用 latin 字体）。
- **溢出策略：拆页不压字**：正文 16 pt 下限仍放不下时，保留能放下的最长前缀，其余放到续页（同版式、标题加 “(cont.)”、保留原备注/证据）；单条仍放不下才标 overflow。slide_plan.effective.json 为最终页序列，校验用它。
- **占位符回退**：标题/正文/副标题占位符缺失时，在安全区内用文本框写入并在 allbacks 记录；测试中 “Title Only” 版式正文自动回退，校验与审计均通过。
- **图表编号与图注**：plan 给 label/caption 时在图下生成图注盒（“Figure 1. …”，居中，11→9 pt），收集 igure_numbers；图片格式不支持或路径缺失时记录 error/missing，该页其余元素照常生成。
- **表格**：支持 plan 	able（columns/rows/label/caption）→ 原生 PowerPoint 表格（表头加粗、表格字号阶梯 18→10 pt、可带表注），放在内容/表格占位符几何内。
- **审计扩展**（udit_layout）：标题占位符几何在同一版式的页间一致；页码文本等于页序；图注与表格计数；**主题文字/背景对比度**（WCAG 比值，<3.0 报警）；显式 run 字体清单；溢出估算改用演示文稿主题字体。
- **回归**：demo 5 页仍 alidation.ok = true、udit.ok = true（对比度 21.0、图注 1 张、页码匹配）；边界测试：中文标题/要点通过、6 条超长要点拆成 3 页且无溢出、表格带表注 1 张表/1 张图注、Title Only 版式回退文本框，全部 alidation.ok = true。
- 
un_case 现在用 slide_plan.effective.json 做校验，并在 
esult.json 里带上 layout_report。

## 好效果

**实际做过的验证（合成样例，非正式测试结果）**：

| 验证 | 结果 |
|---|---|
| 默认模板（11 版式、含页脚/页码占位符、主题字体 Calibri）剖析 | 10×7.5 in；roles：title 1 / content 8 / picture 5 / footer 11 / slide_number 11；主题 major/minor Calibri；色系完整 |
| 5 页幻灯片计划套入模板 | 版式 = Title Slide + 4×Title and Content；标题字号 32/40 pt（按阶梯）、正文 28 pt；图片 4.76×3.05 in 且 `aspect_preserved: true`；每页有页脚与页码（10 pt） |
| 模板审计 | `masters_unchanged / layouts_unchanged / theme_unchanged = true`；尺寸 10×7.5 in 与模板一致；所用布局均在模板中；主题字体存在；自由文本框 0 个 |
| 逐页校验 | `validation.ok = true`：无溢出风险、证据全部解析、数字均在论文中、备注齐全、5 ≤ 10 页 |
| 版式审计 | `layout_audit.ok = true`：title sizes {32, 40}、body sizes {20, 28} 全在阶梯上；形状均在页面内；图片未拉伸；页脚/页码齐全 |
| 多图并排 | 两图同页自动横向切分：各 2.32×1.48 in，`aspect_preserved: true` |
| 起始稿路径 | `deck_to_plan.py` 把 5 页 deck 转回 5 页计划（文字+备注） |
| 无渲染器 | 不声称预览，`limits` 写明 LibreOffice 缺失 |

**与基础 Agent 的差别（可复核）**：本 Skill 把"模板套用"做成**可审计**的：`template_profile.json`
给出模板的版式/占位符/主题；`layout_report.json` 逐页记录角色→版式、字号阶梯选择、图片容器与
纵横比、页脚/页码；`layout_audit.json` 给出整册一致性（字号集合、自由文本框 0、页脚/页码、边界、
纵横比）与导出对照；`validation.json` 给出模板审计与内容核对。基础 Agent 通常直接生成新页面，
无法证明版式与母版被继承、也无法逐页核对一致性。

## 限制

- 字号阶梯是**字体度量估算**（贪心换行），不是像素级渲染；
- 适配只设置段落字号（不改字体族/颜色），字体与颜色仍来自模板主题；
- 图片按内容区等比放置，不做自动裁切填充（以免裁掉坐标轴/图例）；
- CJK 主题字体被剖析，但估算用 latin 字体；
- 不做内容生成与翻译：文字来自计划/起始稿；
- 起始稿转计划只带文字与备注，图片路径需补充；
- 渲染与字体可用性取决于运行环境（有 `soffice` 时提供 PDF/PNG 对照）。

## 可复现性

`template_profile.json`（模板结构）、`layout_report.json`（逐页决策）、`layout_audit.json`、
`validation.json`（模板审计与内容核对）、`evidence_map.json`、`paper.json`、`run.log`（每步命令
与输出）；同一输入重跑得到同一版式与同一审计结果。
