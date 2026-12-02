"""Local OCR through Windows' built-in engine (winocr). Nothing leaves the PC here."""
from __future__ import annotations

from core.errors import JarvisError


def _get(obj, name, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _rect(word):
    rect = _get(word, "bounding_rect") or _get(word, "bounding_box") or _get(word, "rect")
    if rect is None:
        return None
    try:
        return tuple(float(_get(rect, key)) for key in ("x", "y", "width", "height"))
    except (TypeError, ValueError):
        return None


def parse_ocr_result(result, scale: float = 1.0) -> dict:
    """Turn an OCR result into {'text': ..., 'lines': [{text, x, y, w, h}]} in original pixels."""
    lines = []
    for line in _get(result, "lines") or []:
        text = str(_get(line, "text") or "").strip()
        if not text:
            continue
        entry = {"text": text}
        rects = [r for r in (_rect(w) for w in (_get(line, "words") or [])) if r]
        if rects:
            x0 = min(r[0] for r in rects)
            y0 = min(r[1] for r in rects)
            x1 = max(r[0] + r[2] for r in rects)
            y1 = max(r[1] + r[3] for r in rects)
            entry.update(x=int(x0 / scale), y=int(y0 / scale), w=int((x1 - x0) / scale), h=int((y1 - y0) / scale))
        lines.append(entry)
    text = str(_get(result, "text") or "").strip() or "\n".join(l["text"] for l in lines)
    return {"text": text, "lines": lines}


def find_text(lines: list, needle: str) -> list:
    """Lines containing the text, with their centre point."""
    wanted = needle.lower().strip()
    found = []
    for line in lines:
        if wanted and wanted in line["text"].lower() and "x" in line:
            found.append({"text": line["text"], "x": line["x"] + line["w"] // 2, "y": line["y"] + line["h"] // 2})
    return found


def run_ocr(img, lang: str = "en") -> dict:
    try:
        import winocr
    except ImportError:
        raise JarvisError("OCR needs the winocr package. Run: pip install winocr") from None
    rgb = img.convert("RGB")
    scale = 1.0
    if max(rgb.size) > 3800:
        scale = 3800 / max(rgb.size)
        rgb = rgb.resize((int(rgb.width * scale), int(rgb.height * scale)))
    try:
        result = winocr.recognize_pil_sync(rgb, lang)
    except Exception as exc:
        raise JarvisError(
            f"OCR failed ({type(exc).__name__}: {str(exc)[:150]}). The English OCR language pack may be missing."
        ) from None
    return parse_ocr_result(result, scale)