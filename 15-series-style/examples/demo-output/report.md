# 系列图风格统一报告

## 1. 输入

- 图稿: fig1_workflow.svg, fig2_workflow.svg
- 素材: qc_badge.svg
- 参考图: 无
- 样式来源: default, style-requirements.json:palette, style-requirements.json:font, style-requirements.json:sizes, style-requirements.json:strokes, style-requirements.json:text_color, style-requirements.json:background, style-requirements.json:edge_color


## 2. 统一后的样式

- 配色: #0072b2, #e69f00, #009e73, #cc79a7, #56b4e9, #d55e00
- 字体: Arial, Helvetica, DejaVu Sans
- 字号: {"title": 12.0, "label": 10.0, "tick": 9.0, "small": 8.0}
- 线宽: {"thin": 0.8, "normal": 1.2, "thick": 2.0}

## 3. 图稿处理

- `fig1_workflow.unified.svg` + `fig1_workflow.unified.png`：样式一致=True，内容保持=True，重绘/改样式记录={"colour_mapping": {"#ff6666->#cc79a7": 1, "#990000->#d55e00": 2, "stroke:3->2": 3, "#6699ff->#56b4e9": 1, "#000099->#0072b2": 1, "#333333->#1a1a1a": 1}, "size_mapping": {"14->12": 2}}
- `fig2_workflow.unified.svg` + `fig2_workflow.unified.png`：样式一致=True，内容保持=True，重绘/改样式记录={"colour_mapping": {"#66cc66->#009e73": 1, "#226622->#009e73": 2, "stroke:1->0.8": 3, "#112211->#1a1a1a": 3, "#cccc66->#cc79a7": 1, "#665522->#d55e00": 1}, "size_mapping": {"11->12": 2}}

## 4. 一致性校验

- 整体：**通过**
- 系列一致性：{"ok": true, "fonts": ["Arial"], "sizes": [9.0, 10.0, 12.0], "strokes": [0.8, 2.0], "palette_share": 1.0, "palette_used": ["#0072b2", "#009e73", "#56b4e9", "#cc79a7", "#d55e00"]}


## 4b. 导出与可复现证据

- PNG 预览：2/2 张；光栅化器：pymupdf
- 系列总览：series_preview.png
- 仅样式属性变化：`restyle_diff.json`（geometry_changed 必须为 false）；结构哈希比对见 `validation.json` 的 preserved 项
- 素材使用：见 `asset_map.json` 的 used_in


## 5. 限制与人工确认

- 只改写样式属性（字体/字号/颜色/线宽），不重绘几何、文字与嵌入图像
- 无法识别的颜色按最近色映射到调色板；如需保留品牌色请明确写入 style 要求
- 若环境无 SVG 光栅化器（cairosvg/PyMuPDF/rsvg-convert/inkscape），仅交付可编辑 SVG，PNG 预览缺失
