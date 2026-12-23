# 科研绘图·系列图的素材与风格统一（G01）· 提交说明

## 好任务

一篇论文或一套汇报里往往有多张插图：同类对象在不同图里画法不同、配色不统一、字体也不一致；
新增或替换一张图时又要重新调视觉细节。靠"每次让生图模型再画一张"只会越画越散，因为每次
生成的配色、线宽、视角都不相同。真正值得做的是：**把系列风格固化成一份样式配置，把
"改样式"与"改内容"分开**——既有图只改样式属性、内容一字不动；新增图沿用同一套配置；
素材有映射、样式有配置、每一步有校验。

## 好作品

**输入**：已有图稿（SVG，可含 PNG/PDF）、素材库（`assets/`）、样式要求
（`style*.json` / `style*.md` / `case.json.style`）、对象说明、可选 `figure_spec.json`
（新增/替换的图）。

**调用**：

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

**流程**：

1. **样式统一（style kit）**：按"显式要求 → 样式文件 → 默认"的顺序确定调色板、字体、
   字号、线宽、文字/背景/边框色，写入 `style.json` 并注明来源；
2. **改样式不改内容**：`restyle_svg.py` 只重写 `font-family / font-size / fill / stroke /
   stroke-width` 与 CSS；几何、文字、元素数量、`viewBox`、`<image>` 全部保持原样，
   每个替换（`#ff6666→#cc79a7`、`font-size 14→12`）都计数记录；
3. **新增/替换图**：`figure_spec.json` 描述节点（方框）、连线、注释；`build_spec.py` 用
   同一 style kit 画出**可编辑 SVG**（文字仍是 `<text>`）与 **300 dpi PNG**，箭头连到方框
   边而不是中心，坐标自动贴合内容；
4. **校验**：`validation.json` 给出三项——样式合规（字体/字号/线宽/调色板）、内容保持
   （文字列表、逐标签元素数、图像数、`viewBox` 逐个比对）、系列一致（单一字体、调色板
   占比 1.0）；
5. **素材映射**：`asset_map.json` 记录每个素材的 sha256、被哪些图使用、角色；新增图时
   查表复用同一素材而不是重新生成；
6. **生图模型使用规则**（平台提供图像工具时）：只用于素材库没有的插图/图标；固定简报
   （调色板十六进制、统一线宽、白底、扁平矢量、无文字/数字/水印）、同种子同尺寸；
   **图内不放任何文字**——文字、箭头、数字一律作为矢量文本加入，保证可编辑与准确；
   生成结果写入 `assets/` 并在 `asset_map.json` 记录 prompt/seed/model/sha256。

**产出**：`figures/*.unified.svg`（+PNG，若有光栅化器）、`figures/<新建>.svg|.png`、
`style.json`、`asset_map.json`、`validation.json`、`report.md`、`result.json`
（`case_id` + `output_contract` 字段映射）、`raw/`、`run.log`。

**异常处理**：PNG/PDF 图稿无法改样式 → 记入 `limits`，其余图照常处理；无样式文件 → 用默认
kit 并注明 `source: default`；无 SVG 光栅化器（cairosvg/rsvg-convert/inkscape）→ 交付可编辑
SVG 并把 PNG 缺失写进 `limits`；`figure_spec.json` 缺节点/边 → 跳过并记录；未知颜色 →
映射到最近调色板色并记录；没有图稿 → `failed` 并说明。

## 好效果（本轮迭代）

- **PNG 预览补全**：此前环境没有 cairosvg/rsvg/inkscape，重构出的 SVG 无 PNG 预览（交付缺项）；现在光栅化顺序加入 **PyMuPDF（pymupdf/fitz）**，演示两张统一 SVG 都产出 300 dpi PNG（`rasteriser: pymupdf`、`png_previews` 计数进 validation）；并新增 `figures/series_preview.png` 系列总览拼图。
- **栅格图稿不再放弃**：输入为 PNG/JPEG 时，按样式工具包调色板做**无抖动颜色映射**（Pillow），输出统一 PNG 并用 SVG 包装（内嵌 data URI），与矢量图交付同一组文件；`check_raster_style` 校验调色板占比并在 limits 中如实说明文字/几何仍是栅格不可编辑。
- **参考图样式推断**：当输入提供参考图（路径/文件名含 `reference`/`参考`，或 `case.json` 的 `reference*` 字段）且没有显式样式要求时，从参考图推断**调色板**（按频率取色，剔除白/黑与近灰）、**字体**、**字号**（排序映射到 small/tick/label/title）与**线宽**（min/中位/max）；显式要求优先；来源写入 `style.inferred` 与 `style.source`，参考图本身不参与重构、不进入输出。
- **仅样式改动可证明**：新增**非样式属性结构哈希**（几何、id、`href` 等）比对（`preserved.structure_preserved`）与 `restyle_diff.json`（逐属性改动计数；`geometry_changed` 必须为 false），把“内容未动”从文字断言变成可核验记录。
- **素材对应关系补全**：扫描重构后 SVG 的 `<image href>` 把引用的素材记入 `asset_map.used_in`；新建图的图像节点同样归并到素材映射（此前 only built 节点记录，重构图引用缺失）。
- **参考/素材分类修正**：资产判定由“整条路径含 asset/素材”改为按目录段/文件名判定，避免 `fig_with_asset.svg` 这类图稿被误判为素材；`assets/` 目录、文件名以 asset 开头/含 素材、`.pdf` 仍归资产。
- **回归**：demo `success`（2 张统一 SVG + 2 张 PNG + 系列总览，`validation.ok=true`，`structure_preserved=true`，`restyle_diff.geometry_changed=false`）；混合边界（PNG 图稿、引用素材的 SVG、图像节点新增图）`success`，raster 1 张、PNG 预览 4 张、素材 used_in 正确；参考图推断场景 `success`（调色板 `#012a4a/#2a6f97/#a9d6e5/#333333`、Times New Roman、18/13/10，参考图不出现在输出）。

## 好效果

**实际做过的验证（合成样例，非正式测试结果）**：

| 验证 | 结果 |
|---|---|
| 两张风格不同的小图（Times/Comic Sans，字号 14/11，颜色 #ff6666/#66cc66，线宽 3/1） | 统一为 Arial、字号取自 {8,9,10,12}、调色板色、线宽 2.0；文字/元素数/`viewBox` 不变；`validation.ok = true`，`palette_share = 1.0` |
| 新增一张图（`figure_spec.json`，3 个方框 2 条箭头） | 生成可编辑 SVG + 300 dpi PNG，样式校验通过；箭头连接方框边缘，坐标自动贴合 |
| 无光栅化器的环境 | SVG 照常交付，PNG 缺失写入 `limits`（不静默） |

**与基础 Agent 的差别（可复核）**：本 Skill 的"统一"是**机械可验证**的——`validation.json`
逐项给出字体集合、字号集合、线宽集合、调色板占比、内容是否被改动；`style.json` 与
`asset_map.json` 是可继续复用的配置；新增图不需要重新设计风格。基础 Agent 通常只给建议或
重画一张，无法保证系列一致与内容零改动。

## 限制

- 只处理 SVG 图稿的样式改写；PNG/PDF 图稿无法改写样式属性（只能整张替换）；
- PNG 预览依赖运行环境是否有 cairosvg / rsvg-convert / inkscape；
- 颜色按最近 RGB 映射，调色板外的"品牌色"会被替换（需要保留时请写进样式要求）；
- 生图模型由运行环境提供，本 Skill 不自行调用；无图像工具时改用矢量图标；
- 不负责统计图表（测量数据可视化属于另一类任务）。

## 可复现性

`raw/`（输入快照 + sha256）、`style.json`（样式配置）、`asset_map.json`（素材映射）、
`validation.json`（逐项校验）、`report.md`、`result.json`、`run.log`；同一输入重跑得到同一
输出。
