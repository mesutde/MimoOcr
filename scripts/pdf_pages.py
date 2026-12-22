#!/usr/bin/env python3
"""Taranmis (goruntu tabanli) PDF sayfalarini OCR icin goruntuye cevirir.

Usage: pdf_pages.py --pdf <dosya> --out-dir <klasor> [--pages 1,3,5]

PDF sayfalarindaki gomulu goruntuleri (JPEG / Flate / CCITT / JPX ...)
pypdf + Pillow ile cikarip PNG olarak kaydeder. Sayfa donusu (/Rotate)
uygulanir; cok buyuk sayfalar bellege sigmasi icin sinirlanir.

Sonuc stdout'a UTF-8 JSON olarak yazilir:
  {"images": [{"page": 1, "index": 0, "path": "...", "width": 1240, "height": 1760}],
   "errors": ["..."]}
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

# Cok kucuk gorseller (logo/ikon) OCR'a verilmez.
MIN_SIDE = 32
# Asiri buyuk taramalarda (or. 600 dpi) bellek/sure patlamasini onler.
MAX_SIDE = 4500


def _apply_rotation(img, rotation: int):
    """PDF /Rotate degeri (saat yonunde) goruntuye uygulanir."""
    rot = rotation % 360
    if rot == 90:
        return img.rotate(-90, expand=True)
    if rot == 180:
        return img.rotate(180, expand=True)
    if rot == 270:
        return img.rotate(90, expand=True)
    return img


def _normalize_mode(img):
    """PNG'ye yazilabilir bir renk moduna cevirir."""
    if img.mode in ("RGB", "RGBA", "L", "1"):
        return img
    try:
        if img.mode == "P":
            if "transparency" in img.info:
                return img.convert("RGBA")
            return img.convert("RGB")
        return img.convert("RGB")
    except Exception:
        return img.convert("RGBA")


# Rust tarafinin yerellestirdigi makine-okunur hata isaretleri (stderr basi).
PDF_LOCKED_MARK = "MIMO_PDF_LOCKED"
PDF_PASSWORD_MARK = "MIMO_PDF_PASSWORD"
PDF_CRYPTO_MARK = "MIMO_PDF_CRYPTO"


def _pdf_error_mark(exc: BaseException) -> str:
    """PDF acma/okuma hatasini makine-okunur isarete cevirir (yoksa '')."""
    if isinstance(exc, PermissionError):
        return PDF_LOCKED_MARK
    errno = getattr(exc, "errno", None)
    winerror = getattr(exc, "winerror", None)
    if errno in (13, 16, 26, 32, 33) or winerror in (5, 32, 33):
        return PDF_LOCKED_MARK
    name = type(exc).__name__
    if name in ("WrongPasswordError", "FileNotDecryptedError"):
        return PDF_PASSWORD_MARK
    if name == "DependencyError" or "cryptography" in str(exc).lower():
        return PDF_CRYPTO_MARK
    return ""


def _limit_size(img):
    w, h = img.size
    longest = max(w, h)
    if longest > MAX_SIDE:
        from PIL import Image

        k = MAX_SIDE / float(longest)
        new_size = (max(1, round(w * k)), max(1, round(h * k)))
        try:
            resample = Image.Resampling.LANCZOS
        except Exception:  # eski Pillow
            resample = Image.LANCZOS
        img = img.resize(new_size, resample)
    return img


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--pdf", required=True)
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--pages", default="")
    ns = ap.parse_args()

    pdf_path = Path(ns.pdf)
    if not pdf_path.is_file():
        print(f"pdf not found: {pdf_path}", file=sys.stderr)
        return 1
    out_dir = Path(ns.out_dir)
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        print(f"out dir error: {e}", file=sys.stderr)
        return 1

    wanted: set[int] = set()
    if ns.pages.strip():
        for part in ns.pages.split(","):
            part = part.strip()
            if part.isdigit():
                wanted.add(int(part))

    try:
        from pypdf import PdfReader
    except ImportError as e:
        print(f"pypdf not available: {e}", file=sys.stderr)
        return 2
    images: list[dict] = []
    errors: list[str] = []
    try:
        reader = PdfReader(str(pdf_path))
        # Sifreli PDF: bos parola/sahip kilidi burada dogrulanir; acma
        # parolasi gerekiyorsa FileNotDecryptedError yukari cikar.
        total = len(reader.pages)
    except Exception as e:
        mark = _pdf_error_mark(e)
        if mark:
            print(f"{mark}: {e}", file=sys.stderr)
        else:
            print(f"pdf open error: {e}", file=sys.stderr)
        return 3

    for pi in range(total):
        page_no = pi + 1
        if wanted and page_no not in wanted:
            continue
        try:
            page = reader.pages[pi]
        except Exception as e:
            errors.append(f"page {page_no}: {e}")
            continue
        try:
            rotation = int(page.rotation or 0)
        except Exception:
            rotation = 0
        try:
            page_images = list(page.images)
        except Exception as e:
            errors.append(f"page {page_no}: {e}")
            continue
        for idx, im in enumerate(page_images):
            try:
                pil = im.image
                if pil is None:
                    continue
                w, h = pil.size
                if w < MIN_SIDE or h < MIN_SIDE:
                    continue
                pil = _apply_rotation(pil, rotation)
                pil = _normalize_mode(pil)
                pil = _limit_size(pil)
                dest = out_dir / f"page-{page_no:04d}-{idx:02d}.png"
                try:
                    pil.save(dest, format="PNG")
                except Exception:
                    pil.convert("RGB").save(dest, format="PNG")
                images.append(
                    {
                        "page": page_no,
                        "index": idx,
                        "path": str(dest.resolve()),
                        "width": pil.size[0],
                        "height": pil.size[1],
                    }
                )
            except Exception as e:
                errors.append(f"page {page_no} image {idx}: {e}")

    sys.stdout.write(json.dumps({"images": images, "errors": errors}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
