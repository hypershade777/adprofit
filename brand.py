"""Логотип: поклади assets/logo.png (або .jpg/.webp) — з'явиться в шапці та на вкладці браузера."""
import base64
import io
from pathlib import Path

from PIL import Image

ASSETS = Path(__file__).parent / "assets"
HEAD = (.12, .06, .70, .64)  # частки кадру з головою робота для маленького значка


def _find():
    return next((p for n in ("logo.png", "logo.jpg", "logo.jpeg", "logo.webp")
                 if (p := ASSETS / n).exists()), None)


def favicon():
    path = _find()
    if not path:
        return "📊"
    image = Image.open(path).convert("RGBA")
    w, h = image.size
    box = (int(HEAD[0] * w), int(HEAD[1] * h), int(HEAD[2] * w), int(HEAD[3] * h))
    return image.crop(box).resize((128, 128), Image.LANCZOS)


def logo_image(size: int):
    path = _find()
    if not path:
        return None
    image = Image.open(path).convert("RGB")
    image.thumbnail((size, size), Image.LANCZOS)
    return image


def img_tag() -> str:
    path = _find()
    if not path:
        return ""
    image = Image.open(path).convert("RGB")
    image.thumbnail((220, 220), Image.LANCZOS)
    out = io.BytesIO()
    image.save(out, "WEBP", quality=88)
    return f'<img class="logo" alt="" src="data:image/webp;base64,{base64.b64encode(out.getvalue()).decode()}">'
