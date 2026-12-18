# 科研绘图 · S06 规范导出与文件检查 · 提交说明

## 好任务

科研图在作图软件里预览正常，导出后却常常出问题：边缘文字被裁、特殊符号（µ、°、℃）缺字、
文件打不开；物理尺寸、分辨率、颜色模式、压缩方式、字体嵌入、透明度、线宽任一不合要求，图稿
就进不了投稿流程。更麻烦的是"自证"：很多检查报告写的是"应该没问题"，而不是从导出文件里量
出来的数。真正值得做的是：**按技术要求配置实际导出，再把导出文件读回来逐项实测**，给出
required / measured / pass 与 all_pass，并如实说明做不到的项目。

## 好作品

**入口**：

```bash
python3 /skills/weekly-skill/scripts/run_case.py --input /input --out /app/output
```

（自动发现要求 JSON 与 `make_figure` 脚本后调用导出器；也支持题面约定的直接调用：）

```bash
python3 /skills/weekly-skill/scripts/export_artwork.py <requirements.json> <plot_script.py> <output_dir>
```

`export_artwork.py` 导入作图脚本、调用 `make_figure()` 得到 matplotlib Figure，按 JSON 要求
导出，再把**实际写出的文件**读回来生成 `preflight.json` 与 `result.json`。

**流程**：

1. **自动发现**：`run_case.py` 在 /input 中识别要求 JSON（含包装）与定义 `make_figure` 的脚本，再调用导出器；
2. **读取要求**：`file_name`、`format`（TIFF/PDF/EPS）、物理尺寸（in/mm/cm 或 `{width,height,unit}`）、
   `dpi`、`color_mode`、`compression`、`font`、`embed_fonts`、`transparency`、`line_width`
   （数值或 `{min,max}`）、`max_file_size_kb`/`max_file_size`、`vector`、`bit_depth`；
   兼容常见别名与单位后缀（"300 dpi"、"2 MB"）。
3. **导出前准备**：按物理尺寸 `set_size_inches` 并 `tight_layout`（防止文字被裁）；对每个
   文本施加要求的字体并检查缺字；按 min/max 夹取或设置线宽；灰度要求时转换文字/线/色块颜色；
   用 tight bbox 对比页面判断是否真的裁切。
4. **导出**：TIFF 经 Pillow 控制模式（RGB/RGBA/L/LA/CMYK）、压缩（LZW/Deflate/PackBits/JPEG/
   None）与 dpi；PDF 用 `pdf.fonttype=42` 嵌入 TrueType，可透明背景；EPS 用 `ps.fonttype=42`
   （EPS 无 alpha，透明会被压平并如实说明）。
5. **预检（全部实测）**：
   - TIFF：用 Pillow 读回——像素、dpi、物理尺寸、模式、压缩、alpha；
   - PDF：读文件——`%PDF` 头、页数、MediaBox（pt）、`/BaseFont` 字体、`/FontFile*` 是否嵌入、
     颜色空间 token、图像 XObject 数、**页面背景路径后的算符是 `f`（不透明）还是 `n`（透明）**、
     解压内容流数 `BT` 文本块；
   - EPS：读 PostScript——`%%BoundingBox`、字体、`setrgbcolor`/`setgray`、透明算符。
5. **输出**：`preflight.json`（`checks` 列表 + `items` 字典，逐项 `required/measured/pass`；每项同时平铺在顶层同名键，并提供 `size`/`dpi`/`font`/`line_width`/`max_file_size` 别名；
   `all_pass`，`measurements` 原始实测值，`notes`，`tools`）、`result.json`（`case_id`、`output_contract` 字段映射及顶层同名字段、文件列表、预检摘要、限制）、命令行一行 JSON 摘要。

**如实报告规则**：矢量 PDF/EPS 没有固定 dpi——报告写"vector (dpi not applicable)"，只有在
未嵌入位图时才通过；请求的字体缺失 → `font_installed` 失败并记入 limits（即使已用回退字体完成
导出）；EPS 请求透明 → 压平并说明、透明检查不通过；不启动外部软件、不声称"已在 Illustrator/
Photoshop 验证"；裁切由几何检测（tight bbox 对比页面）给出；不适用的项 `pass: null`，不计入
`all_pass`。

**异常处理**：不支持的格式 → failed 并说明；缺 `make_figure()` → failed 并记录错误；文件大小
超限 → 文件仍写出、`file_size` 失败；画布过小装不下内容 → `content_complete` 失败并给出越界
英寸数；PDF 含位图却要求 dpi → `resolution_dpi` 失败。

## 好效果

**实际做过的验证（合成样例，非正式测试结果）**：

| 验证 | 结果 |
|---|---|
| TIFF：3.5×2.8 in / 300 dpi / RGB / LZW / 线宽 0.5–2.0 pt / ≤3 MB | `all_pass: true`；实测 3.5×2.8 in、dpi `[300, 300]`、模式 RGB、压缩 `tiff_lzw`、无 alpha、92 KB；原图 2.4 pt 与 0.3 pt 线宽被夹到 0.5–2.0 |
| PDF：3.5×2.8 in / 嵌入字体 / 矢量 / 不透明 | `all_pass: true`；MediaBox 252×201.6 pt、`+DejaVuSans` 且 `/FontFile2` 嵌入、0 张位图、背景为 `f`（不透明） |
| EPS：3.5×2.8 in / 嵌入字体 / 矢量 | `all_pass: true`；BoundingBox 3.5×2.806 in、`FontType 42`；无裁切、无缺字（µ、° 都通过） |
| 变体：TIFF+透明（RGBA）、TIFF+CMYK+Deflate、TIFF+灰度+LZW、PDF+透明 | 四个变体均 `all_pass: true`（PDF 透明用内容流 `n` 判定） |
| 边界：缺字体 / 不支持格式 / 无 `make_figure` / 大小限制过紧 / 1.0×0.8 in 小画布 | 分别：`font_installed` 失败并记 limits；failed；failed；`file_size` 失败；`content_complete` 失败（检测到裁切） |

**与基础 Agent 的差别（可复核）**：本 Skill 的预检是**读回文件后的实测值**（PDF 解压内容流
验透明与文本、TIFF 读 dpi/模式/压缩、EPS 读 BoundingBox/字体），而不是"按参数推断"；每项都
有 required/measured/pass，`all_pass` 明确汇总；做不到的（EPS 透明、矢量图 dpi、外部软件兼容）
都如实写明。

## 限制

- 灰度转换作用于文字/线/色块，嵌入的位图不重新量化；
- CMYK 仅支持 TIFF（Pillow 转换），PDF/EPS 不产出 CMYK；
- PDF 字体名从 `/BaseFont` 读取（子集前缀已剥离匹配）；
- 未调用外部渲染器，不声称"能在某软件打开"；
- EPS 物理尺寸来自 `%%BoundingBox`，为整数点（3.5×2.8 in 可能读作 3.500×2.806 in）；
- 不新增科学内容或重新设计图稿。

## 可复现性

`requirements*.json`、`make_figure.py`、导出的实际文件、`preflight.json`（含原始实测值）、
`result.json`、tools 版本（Python/matplotlib/Pillow）；同一输入重跑得到同一导出与同一预检。
