"""Text and supported formatting for the five optional Google Sheets columns."""
import re
from colorsys import rgb_to_hsv
from dataclasses import dataclass
from html import escape

from bs4 import NavigableString, Tag

from zalo_bot.integrations.data_sources import promotion_text


POST_FIELDS = ("title", "policy", "promotion", "description", "contact")
HEX_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
ZWSP = "\u200b"
# Skip links, then match Vietnamese mobile and landline numbers.
PHONE = re.compile(
    r"(?:https?://|www\.|zalo\.me/|tel:)\S+|"
    r"(?<![\w+])(?P<number>(?:0|\+?84)[ .\u00a0-]?"
    r"(?:[35789](?:[ .\u00a0-]?\d){8}|2(?:[ .\u00a0-]?\d){9}))(?!\w)", re.I
)


def zalo_color(color):
    """Zalo Web drops pasted colors outside its rich-text palette."""
    if not HEX_COLOR.fullmatch(color):
        return ""
    hue, saturation, value = rgb_to_hsv(*(v / 255 for v in bytes.fromhex(color[1:])))
    if saturation < 0.25 or value < 0.25:
        return ""
    degrees = hue * 360
    if degrees < 15 or degrees >= 345:
        return "#db342e"
    if degrees < 40:
        return "#f27806"
    if degrees < 68:
        return "#f7b503"
    if degrees <= 165:
        return "#15a85f"
    return ""


@dataclass(frozen=True)
class TextRun:
    text: str
    bold: bool = False
    color: str = ""

    @property
    def html(self):
        value = escape(self.text)
        if color := zalo_color(self.color):
            value = f'<span style="color:{color}">{value}</span>'
        return f"<strong>{value}</strong>" if self.bold else value


def separate_phone_digits(runs):
    """Break phone autodetection without changing the Sheet or rich-text boundaries."""
    text = "".join(run.text for run in runs)
    breaks = set()
    for match in PHONE.finditer(text):
        if number := match["number"]:
            digits = [i for i, char in enumerate(number, match.start()) if char.isdigit()]
            breaks.update((digits[-7], digits[-4]))
    if not breaks:
        return runs
    result = []
    offset = 0
    for run in runs:
        value = "".join((ZWSP if i in breaks else "") + char for i, char in enumerate(run.text, offset))
        result.append(TextRun(value, run.bold, run.color))
        offset += len(run.text)
    return tuple(result)


def webhook_fields(row):
    """Validate run lengths against the signed display strings before slicing."""
    styles = row.get("styles", {})
    error = "Định dạng chữ AB–AF không hợp lệ. Kiểm tra lại các ô tùy chọn."
    if not isinstance(styles, dict) or set(styles).difference(POST_FIELDS):
        raise ValueError(error)
    fields = {key: row.get(key, "") for key in POST_FIELDS}
    formatted = {}
    for key, segments in styles.items():
        text = fields[key]
        if not isinstance(segments, list) or not segments:
            raise ValueError(error)
        runs = []
        start = 0
        for segment in segments:
            if not isinstance(segment, list) or len(segment) != 3:
                raise ValueError(error)
            size, bold, color = segment
            if (type(size) is not int or size <= 0 or type(bold) is not bool
                    or not isinstance(color, str) or (color and not HEX_COLOR.fullmatch(color))):
                raise ValueError(error)
            runs.append(TextRun(text[start:start + size], bold, color))
            start += size
        if start != len(text):
            raise ValueError(error)
        formatted[key] = tuple(runs)
    if not promotion_text(fields["promotion"]):
        fields["promotion"] = ""
        formatted.pop("promotion", None)
    return dict(fields, formatted=formatted)


def _cell_runs(node, rules, bold=False, color=""):
    """Read Sheets HTML for the desktop preview without forwarding markup."""
    if isinstance(node, NavigableString):
        yield TextRun(str(node), bold, color)
        return
    if not isinstance(node, Tag) or node.name in ("script", "style"):
        return
    if node.name == "br":
        yield TextRun("\n", bold, color)
        return
    if node.name in ("b", "strong"):
        bold = True
    css = [rules.get(key, "") for key in node.get("class", ())]
    for declaration in ";".join([*css, node.get("style", "")]).split(";"):
        prop, _, value = declaration.partition(":")
        value = value.strip().lower()
        if prop.strip() == "font-weight":
            bold = value in ("bold", "600", "700", "800", "900")
        elif prop.strip() == "color" and HEX_COLOR.fullmatch(value):
            color = "" if value == "#000000" else value
    for child in node.children:
        yield from _cell_runs(child, rules, bold, color)


def html_fields(cells, indexes, rules):
    fields, formatted = {}, {}
    for key in POST_FIELDS:
        column = indexes.get("offer" if key == "promotion" else key)
        if column is None or column >= len(cells):
            continue
        runs = tuple(_cell_runs(cells[column], rules))
        text = "".join(run.text for run in runs)
        if not text.strip() or (key == "promotion" and not promotion_text(text)):
            continue
        fields[key] = text
        if any(run.bold or run.color for run in runs):
            formatted[key] = runs
    return dict(fields, formatted=formatted)
