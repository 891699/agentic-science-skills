# 学术 PPT 生成与编辑 · 提交说明

## 好任务

科研人员反复要把同一份研究材料"翻译"成幻灯片：组会、中期、答辩、评审。难点不是把段落复制
进页面，而是取舍与重排（哪些结果单独一页、方法压到几条、图 3 和图 4 谁先出现），以及**改**：
按指令压缩/换受众/换语言时，术语、符号和数字要与论文一致；模板的母版、字体、配色不能被
覆盖；改一页不能顺手改坏后面所有页；多轮迭代后要能回到上一版、说清哪一版是交付版；导出后
版式不塌、字体不丢。

现有工具常见的失败：整段摘要塞进文本框；数字抄错或按印象取整；图注和图上标注对不上；模板
被覆盖；改一页改坏母版；导出 PDF 后字体替换；多轮迭代后无法回退、说不清版本。**真正值得做
的是把"生成 → 指令化编辑 → 版本/差异 → 可编辑产物 + 逐页证据 + 渲染校验"做成一条可复核的
链。**

## 好作品

**调用**：

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

`run_case.py` 自动识别输入并选择链：论文+模板+`slide_plan.json` → 提取/建稿/校验；起始稿+
`edit_plan.json` → 按操作编辑并记录版本/差异后校验；只有起始稿 → 快照 + 校验；只有论文 →
提取并生成待填的 `slide_plan.template.json`。

| 脚本 | 职责 |
|---|---|
| `extract_paper.py` | PDF（PyMuPDF）/DOCX/MD/TXT → 逐页文本、章节、图/表题注及页码（`paper.json`/`paper.md`） |
| `build_deck.py` | `slide_plan.json` + 模板 → 用模板布局/占位符成稿；文字写入占位符、图片嵌入内容区；**不改母版/尺寸/字体** |
| `deck_edit.py` | **指令化编辑**：`set_title / set_bullets / set_notes / replace_text / set_figure / add_slide / delete_slide / duplicate_slide / move_slide / rollback`；每轮保存快照 `versions/vN.pptx`、追加 `history.json`、生成 `diff_vN.json|md`；**首个失败操作即停、不产生半改状态** |
| `verify_deck.py` | **模板审计**（slideMaster / slideLayouts / theme 的 XML 与模板逐字节一致、幻灯片尺寸一致、所用布局在模板中存在、主题字体/显式字体是否安装）；逐页占位符与备注；**文字溢出风险**（按字体度量的换行估算）；**证据解析**（页引文→页文本、图/表标签→题注）；**页上数字必须在论文中出现**；有 `soffice` 则导出 PDF+逐页 PNG，否则如实记 limits |

**版本与可回退**：`v0` = 收到的起始稿；每次编辑成功生成新版本与差异；`{"op":"rollback",
"version":"v1"}` 可回到任意快照；过期的 `history.json`（v0 哈希与输入不一致）自动丢弃。

**规则**：不设置字体名/颜色、不改母版/布局/主题/幻灯片尺寸；标题 > 80 字符才设 24 pt，文本框
启用自动适配；主张来自论文自身结果，数字/单位/量名逐字抄自论文；备注讲过渡与被问到的补充，
不复述正文；只输出要求语言；图片按比例放入内容区（可选裁切）。

**产出**：`deck.pptx`、`starting_deck.pptx`、`versions/`、`history.json`、`diff_vN.json|md`、
`edit_report.json`、`evidence_map.json`、`validation.json`、`report.md`、`paper.json/md`、
`render/`、`result.json`（`case_id`、`output_contract` 映射、版本与限制）。

## 好效果（本轮迭代）

- **模板保真构建**：不再只用简化 build；有模板时先 	emplate_profile.py 剖析版式/占位符/主题字体/色系，再用 dapt_template.py 按版式与占位符填入，标题/正文走字号阶梯，图片等比放置并可带图注，超长正文按“拆页不压字”处理（续页标题加 (cont.)，写 slide_plan.effective.json），支持表格与占位符回退；缺失主题字体时按已安装回退并显式设置 run，中文 run 自动获得 :ea 字体（ont_resolution 有据可查）。
- **编辑链路增强**（deck_edit.py）：
  - 新操作：dd_bullets / 
emove_bullet / delete_notes / set_footer；dd_slide 可带 evidence；
  - 
eplace_text 现在也替换表格单元格与备注；
  - duplicate_slide 连图片一起复制（blob/位置/尺寸/裁剪），并在 lineage 里标注来源；
  - 每次 add/delete/move/duplicate 都更新 **slide lineage**，写入 edit_report.json.lineage、history.json[*].lineage，并生成 slide_plan.effective.json（最终页 → 原计划页/新增页 spec，含证据；新增页无证据时按标题匹配原计划）——**校验用 effective plan，增删改序后证据核对仍对齐**；
  - 编辑后自动为缺页脚/页码占位符的页克隆 layout 的占位符（10 pt，计数记录）。
- **一致性审计**（新增 udit_layout.py）：标题占位符几何同版式一致、页码文本=页序、图注/表格计数、主题文字/背景 **WCAG 对比度**（<3.0 报警）、自由文本框计数、形状边界、图片纵横比、显式字体清单；有 
ender/deck.pdf 时核对页数/页面尺寸/标题文本/PDF 字体。
- **自动发现与自动计划**：论文优先选 PDF；extract_figures.py 自动从 PDF 裁图；没有 slide_plan.json 时 make_plan.py 自动起草（标题取各节首句、要点为后续句、逐字页引文证据、自动附图、备注含过渡），并在 limits 标注需复核；只有起始稿时用空 edit_plan 走一遍规范化（补页脚/页码）再校验。
- **校验修正**：页脚/页码占位符文本不再被当作正文数字参与“数字必须在论文中”的核对（此前会误报页码数字）。
- **回归验证**：主 demo（起始稿+edit_plan，6 页）9/9 操作成功，alidation.ok=true、udit.ok=true、页脚/页码补齐 6/6、lineage/effective plan 生成；paper-only（自动计划 7 页）与 deck-only（规范化 4 页）均 alidation.ok=true、udit.ok=true；中文与拆页/表格等边界在 dapt_template 侧测试通过。

## 好效果

**实际做过的验证（合成样例，非正式测试结果）**：

| 验证 | 结果 |
|---|---|
| 合成 2 页论文 + 默认模板 + 4 页起始稿 | 提取 2 页/7 章节/Figure 1/Table 1；按计划在模板中建成 4 页 |
| 应用 6 条编辑（改第 2 页标题/要点/备注、改标题页副标题、替换第 3 页图、末尾新增 Take-home 页、替换文本） | 成功生成 v2（5 页）；`diff_v2.md` 精确列出：4→5 页、第 1 页正文、第 2 页标题/正文/备注、第 5 页新增 |
| 模板审计 | `masters_unchanged / layouts_unchanged / theme_unchanged = true`；幻灯片尺寸 10×7.5 in 与模板一致；所用布局均在模板中；主题字体 Calibri 存在；显式字体 0 个 |
| 逐页核对 | `validation.ok = true`：证据全部解析（引文命中页面、图/表标签命中题注）；页上数字均在论文中；备注齐全且非正文重复；文字溢出风险 0；5 ≤ 10 页 |
| 无渲染器环境 | 不声称预览，`limits` 写明 "LibreOffice not installed; PDF/PNG preview not produced" |
| 发现性校验示例 | 一次演示中副标题写入了论文里没有的数字 "10"，预检即报 `numbers not in paper: ['10']` —— 检查是真实生效的 |

**与基础 Agent 的差别（可复核）**：本 Skill 的每次编辑都有 `edit_report.json`（逐操作结果）、
`versions/`（可回退快照）、`history.json`（版本、哈希、操作、差异摘要）与 `diff_vN.md`（逐页
before/after）；每次成稿都有 `validation.json`（模板审计、溢出、证据、数字、备注、渲染）与
`evidence_map.json`。基础 Agent 往往只给一份 pptx，无法逐页出示证据与版本差异。

## 限制

- `duplicate_slide` 只复制标题/正文/备注，不复制图片（操作记录中注明）；
- `set_bullets`/`set_notes` 需要对应占位符，没有占位符的页只能改标题或报错；
- 溢出检查是**字体度量的估算**（换行近似），不是像素级渲染；以渲染结果为准（有渲染器时）；
- 证据/数字检查需要 `paper.json`；只有起始稿的案例只做结构/模板检查；
- 扫描版 PDF 需先 OCR；未自动从 PDF 裁图（在计划中给出图片路径）；
- 不翻译、不生成图表数据、不改母版/主题/字体；
- 渲染与字体可用性取决于运行环境。

## 可复现性

`paper.json`（逐页提取）、`slide_plan.json`/`edit_plan.json`（计划与操作）、`versions/`+`history.json`+`diff_*`
（版本与差异）、`edit_report.json`（逐操作结果）、`evidence_map.json`/`validation.json`（证据与校验）、
`run.log`（每步命令与输出）；同一输入重跑得到同一版本链与同一校验结果。
