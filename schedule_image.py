"""Render validated calendar entries as a shareable table image."""
from io import BytesIO
import os
from pathlib import Path


COLUMNS = (
    ("title", "课程名称", 270),
    ("start", "开始时间", 215),
    ("end", "结束时间", 215),
    ("location", "地点", 260),
)


def wrap_text(text, font, width):
    lines = [""]
    for character in text:
        if lines[-1] and font.getlength(lines[-1] + character) > width:
            lines.append(character)
        else:
            lines[-1] += character
    return lines


def render_png(events):
    try:
        from PIL import Image, ImageDraw, ImageFont
    except ImportError as error:
        raise ValueError("源码运行需要安装 Pillow 才能导出图片。可用 Windows EXE 直接导出。") from error

    fonts = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    regular_path = next((fonts / name for name in ("msyh.ttc", "simhei.ttf", "simsun.ttc")
                         if (fonts / name).is_file()), None)
    if regular_path is None:
        raise ValueError("未找到可用于导出的中文字体。请安装 Windows 简体中文字体后重试。")
    bold_path = fonts / "msyhbd.ttc"
    if not bold_path.is_file():
        bold_path = regular_path
    body = ImageFont.truetype(str(regular_path), 19)
    heading = ImageFont.truetype(str(bold_path), 19)
    title = ImageFont.truetype(str(bold_path), 28)

    margin = 28
    width = sum(column[2] for column in COLUMNS) + 2 * margin
    top = 94
    bottom = top
    rows = []
    for event in events:
        cells = [wrap_text(getattr(event, key), body, size - 28) for key, _, size in COLUMNS]
        height = max(46, 20 + 28 * max(map(len, cells)))
        bottom += height
        if width * (bottom + margin) > 16_000_000:
            raise ValueError("日程太多，无法保存成一张图片。可以导出 ICS 日历文件。")
        rows.append((cells, height))

    image = Image.new("RGB", (width, bottom + margin), "#ffffff")
    draw = ImageDraw.Draw(image)
    draw.text((margin, 15), "课程日程 · 北京时间", fill="#192a3b", font=title)
    draw.rectangle((margin, 56, width - margin, top), fill="#11675d")
    x = margin
    for _, label, size in COLUMNS:
        draw.text((x + 14, 64), label, fill="#ffffff", font=heading)
        x += size

    y = top
    for index, (cells, height) in enumerate(rows):
        draw.rectangle((margin, y, width - margin, y + height), fill="#f0f5f4" if index % 2 else "#f8fafb")
        x = margin
        for lines, (_, _, size) in zip(cells, COLUMNS):
            for line_index, line in enumerate(lines):
                draw.text((x + 14, y + 8 + 28 * line_index), line, fill="#192a3b", font=body)
            x += size
        y += height
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()
