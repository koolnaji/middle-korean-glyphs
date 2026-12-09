#!/usr/bin/env python3
"""Build the Middle Korean assembled-glyph dataset.

Every combination of the Middle Korean initial, medial and final jamo listed
below is written as a sequence of Unicode conjoining jamo (U+1100 block and
extensions) and rendered in five fonts that compose Old Hangul jamo through
OpenType (ljmo/vjmo/tjmo).

Outputs, relative to --out:
  syllables.csv               one row per syllable, shared by all fonts
  data/<font>/*.parquet       grayscale PNG glyph images plus metadata
  qa/summary.json             per-font composition statistics
  qa/<font>_issues.csv        syllables a font failed to compose, lacks, or clips
  docs/                       static browser for GitHub Pages
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
import plistlib
import shutil
import sys
import unicodedata
import uuid
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
from fontTools.ttLib import TTFont
from PIL import Image, ImageDraw, ImageFont, features

RAQM = ImageFont.Layout.RAQM
HERE = Path(__file__).resolve().parent

# ------------------------------------------------------------------ inventory
# (Unicode name suffix, category). Resolved with
# unicodedata.lookup("HANGUL <KIND> <NAME>"), so a wrong name fails loudly.

CHOSEONG = [
    # The 17 initial letters of Hunminjeongeum (1446), in Haerye order
    ("KIYEOK", "basic"), ("KHIEUKH", "basic"), ("YESIEUNG", "basic"),
    ("TIKEUT", "basic"), ("THIEUTH", "basic"), ("NIEUN", "basic"),
    ("PIEUP", "basic"), ("PHIEUPH", "basic"), ("MIEUM", "basic"),
    ("CIEUC", "basic"), ("CHIEUCH", "basic"), ("SIOS", "basic"),
    ("YEORINHIEUH", "basic"), ("HIEUH", "basic"), ("IEUNG", "basic"),
    ("RIEUL", "basic"), ("PANSIOS", "basic"),
    # Gakja byeongseo: doubled letters
    ("SSANGKIYEOK", "doubled"), ("SSANGTIKEUT", "doubled"),
    ("SSANGPIEUP", "doubled"), ("SSANGSIOS", "doubled"),
    ("SSANGCIEUC", "doubled"), ("SSANGHIEUH", "doubled"),
    ("SSANGIEUNG", "doubled"), ("SSANGNIEUN", "doubled"),
    # Yeonseo: light (labial-o-attached) letters
    ("KAPYEOUNPIEUP", "light"), ("KAPYEOUNSSANGPIEUP", "light"),
    ("KAPYEOUNMIEUM", "light"), ("KAPYEOUNPHIEUPH", "light"),
    ("KAPYEOUNRIEUL", "light"),
    # Hapyong byeongseo: consonant clusters (s-, p-, ps- series)
    ("SIOS-KIYEOK", "cluster"), ("SIOS-NIEUN", "cluster"),
    ("SIOS-TIKEUT", "cluster"), ("SIOS-PIEUP", "cluster"),
    ("PIEUP-KIYEOK", "cluster"), ("PIEUP-TIKEUT", "cluster"),
    ("PIEUP-SIOS", "cluster"), ("PIEUP-CIEUC", "cluster"),
    ("PIEUP-THIEUTH", "cluster"),
    ("PIEUP-SIOS-KIYEOK", "cluster"), ("PIEUP-SIOS-TIKEUT", "cluster"),
]

JUNGSEONG = [
    # The 11 basic vowels, in Haerye order
    ("ARAEA", "basic"), ("EU", "basic"), ("I", "basic"), ("O", "basic"),
    ("A", "basic"), ("U", "basic"), ("EO", "basic"), ("YO", "basic"),
    ("YA", "basic"), ("YU", "basic"), ("YEO", "basic"),
    # Two-letter combinations
    ("WA", "two_letter"), ("WEO", "two_letter"),
    ("YO-YA", "two_letter"), ("YU-YEO", "two_letter"),
    # One-letter vowel + I
    ("ARAEA-I", "plus_i"), ("YI", "plus_i"), ("OE", "plus_i"),
    ("AE", "plus_i"), ("WI", "plus_i"), ("E", "plus_i"),
    ("YO-I", "plus_i"), ("YAE", "plus_i"), ("YU-I", "plus_i"),
    ("YE", "plus_i"),
    # Two-letter combination + I
    ("WAE", "three_letter"), ("WE", "three_letter"),
    ("YO-YAE", "three_letter"), ("YU-YE", "three_letter"),
    # Other
    ("SSANGARAEA", "other"),
]

JONGSEONG = [
    # Palljongseongga: the eight finals of 15th-century orthography
    ("KIYEOK", "eight_finals"), ("YESIEUNG", "eight_finals"),
    ("TIKEUT", "eight_finals"), ("NIEUN", "eight_finals"),
    ("PIEUP", "eight_finals"), ("MIEUM", "eight_finals"),
    ("SIOS", "eight_finals"), ("RIEUL", "eight_finals"),
    # Other single finals (jongseong buyong choseong)
    ("IEUNG", "other_single"), ("CIEUC", "other_single"),
    ("CHIEUCH", "other_single"), ("KHIEUKH", "other_single"),
    ("THIEUTH", "other_single"), ("PHIEUPH", "other_single"),
    ("HIEUH", "other_single"), ("PANSIOS", "other_single"),
    ("YEORINHIEUH", "other_single"), ("KAPYEOUNMIEUM", "other_single"),
    ("KAPYEOUNPIEUP", "other_single"),
    # Final clusters
    ("KIYEOK-SIOS", "cluster"), ("NIEUN-SIOS", "cluster"),
    ("NIEUN-PANSIOS", "cluster"), ("RIEUL-KIYEOK", "cluster"),
    ("RIEUL-KIYEOK-SIOS", "cluster"), ("RIEUL-MIEUM", "cluster"),
    ("RIEUL-PIEUP", "cluster"), ("RIEUL-SIOS", "cluster"),
    ("RIEUL-PANSIOS", "cluster"), ("RIEUL-YEORINHIEUH", "cluster"),
    ("MIEUM-SIOS", "cluster"), ("PIEUP-SIOS", "cluster"),
    ("YESIEUNG-SIOS", "cluster"), ("YESIEUNG-PANSIOS", "cluster"),
]

# ---------------------------------------------------------------------- fonts
FONTS = [
    {
        "key": "noto_sans_kr",
        "name": "Noto Sans KR",
        "file": "NotoSansKR-Regular.otf",
        "style": "sans (gothic)",
        "license": "OFL-1.1",
        "source": "https://github.com/notofonts/noto-cjk",
    },
    {
        "key": "noto_serif_kr",
        "name": "Noto Serif KR",
        "file": "NotoSerifKR-Regular.otf",
        "style": "serif (myeongjo)",
        "license": "OFL-1.1",
        "source": "https://github.com/notofonts/noto-cjk",
    },
    {
        "key": "nanum_barun_gothic_yethangul",
        "name": "Nanum Barun Gothic YetHangul",
        "file": "NanumBarunGothic-YetHangul.ttf",
        "style": "sans (gothic)",
        "license": "OFL-1.1",
        "source": "https://hangeul.naver.com/font",
    },
    {
        "key": "nanum_myeongjo_yethangul",
        "name": "Nanum Myeongjo YetHangul",
        "file": "NanumMyeongjo-YetHangul.ttf",
        "style": "serif (myeongjo)",
        "license": "OFL-1.1",
        "source": "https://hangeul.naver.com/font",
    },
    {
        "key": "un_jamo_batang",
        "name": "UnJamoBatang",
        "file": "UnJamoBatang.ttf",
        "style": "serif (batang)",
        "license": "GPL-2.0",
        "source": "https://kldp.net/unfonts/",
    },
]

FONT_SCALE = 0.80          # font size as a fraction of the image size
COMPOSED_MAX_ADVANCE = 1.3  # a composed syllable advances about one em

# Opening of the Hunminjeongeum eonhae (1459), for the preview image
PREVIEW_TEXT = (
    "나랏 말" + "ᄊᆞ" + "미 "
    + "듀ᇰ" + "귁에 달아 문" + "ᄍᆞᆼ"
    + "와로 서르 " + "ᄉᆞᄆᆞᆺ" + "디 아니"
    + "ᄒᆞᆯᄊᆡ"
)

KINDS = ("choseong", "jungseong", "jongseong")

SCHEMA = pa.schema([
    ("id", pa.int32()),
    ("font", pa.string()),
    ("text", pa.string()),
    ("codepoints", pa.string()),
    ("choseong", pa.string()),
    ("jungseong", pa.string()),
    ("jongseong", pa.string()),
    ("choseong_name", pa.string()),
    ("jungseong_name", pa.string()),
    ("jongseong_name", pa.string()),
    ("choseong_category", pa.string()),
    ("jungseong_category", pa.string()),
    ("jongseong_category", pa.string()),
    ("cho_index", pa.int16()),
    ("jung_index", pa.int16()),
    ("jong_index", pa.int16()),
    ("modern_precomposed", pa.string()),
    ("composed", pa.bool_()),
    ("in_cmap", pa.bool_()),
    ("clipped", pa.bool_()),
    ("advance_em", pa.float32()),
    ("image", pa.struct([("bytes", pa.binary()), ("path", pa.string())])),
])
COMPUTED = {"font", "composed", "in_cmap", "clipped", "advance_em", "image"}
SYLLABLE_KEYS = [f.name for f in SCHEMA if f.name not in COMPUTED]


def hf_metadata() -> dict[bytes, bytes]:
    """Schema metadata so Hugging Face `datasets` decodes the image column."""
    dtype = {"float": "float32"}
    feats = {}
    for field in SCHEMA:
        if field.name == "image":
            feats[field.name] = {"_type": "Image"}
        else:
            t = str(field.type)
            feats[field.name] = {"dtype": dtype.get(t, t), "_type": "Value"}
    return {b"huggingface": json.dumps({"info": {"features": feats}}).encode()}


# ------------------------------------------------------------------- helpers
def compat_letters() -> dict[str, str]:
    """Map jamo names (e.g. 'PANSIOS') to Hangul Compatibility Jamo."""
    out = {}
    for cp in range(0x3131, 0x318F):
        name = unicodedata.name(chr(cp), "")
        if name.startswith("HANGUL LETTER "):
            out[name[len("HANGUL LETTER "):]] = chr(cp)
    return out


def resolve(kind: str, entries, compat) -> list[dict]:
    fillers = {"CHOSEONG": ("", "ᅠ"), "JUNGSEONG": ("ᅟ", ""),
               "JONGSEONG": ("ᅟᅠ", "")}
    pre, post = fillers[kind]
    out = []
    for name, cat in entries:
        ch = unicodedata.lookup(f"HANGUL {kind} {name}")
        out.append({
            "char": ch,
            "name": name,
            "category": cat,
            "codepoint": f"U+{ord(ch):04X}",
            "display": compat.get(name, pre + ch + post),
        })
    if len({j["char"] for j in out}) != len(out):
        sys.exit(f"duplicate {kind} jamo in inventory")
    return out


def build_syllables(cho, jung, jong) -> list[dict]:
    rows = []
    for ci, c in enumerate(cho):
        for vi, v in enumerate(jung):
            for ti, t in enumerate(jong):
                text = c["char"] + v["char"] + t["char"]
                nfc = unicodedata.normalize("NFC", text)
                modern = nfc if len(nfc) == 1 and 0xAC00 <= ord(nfc) <= 0xD7A3 else ""
                rows.append({
                    "id": len(rows),
                    "text": text,
                    "codepoints": " ".join(f"U+{ord(x):04X}" for x in text),
                    "choseong": c["char"],
                    "jungseong": v["char"],
                    "jongseong": t["char"],
                    "choseong_name": c["name"],
                    "jungseong_name": v["name"],
                    "jongseong_name": t["name"],
                    "choseong_category": c["category"],
                    "jungseong_category": v["category"],
                    "jongseong_category": t["category"],
                    "cho_index": ci,
                    "jung_index": vi,
                    "jong_index": ti,
                    "modern_precomposed": modern,
                })
    return rows


def draw_glyph(font, text: str, size: int):
    """Render text centred on its ink box at a fixed font size."""
    img = Image.new("L", (size, size), 255)
    d = ImageDraw.Draw(img)
    left, top, right, bottom = d.textbbox((0, 0), text, font=font)
    w, h = right - left, bottom - top
    d.text(((size - w) / 2 - left, (size - h) / 2 - top), text, font=font, fill=0)
    return img, (w > size or h > size)


# -------------------------------------------------------------------- worker
def render_font(job: dict) -> dict:
    cfg = job["font"]
    key = cfg["key"]
    size, cell = job["size"], job["cell"]
    n_cho, n_jung, n_jong = job["shape"]
    out = Path(job["out"])
    path = job["font_path"]

    em = round(size * FONT_SCALE)
    font = ImageFont.truetype(path, em, layout_engine=RAQM)
    tt = TTFont(path, fontNumber=0, lazy=True)
    cmap = tt.getBestCmap() or {}
    tt.close()

    data_dir = out / "data" / key
    data_dir.mkdir(parents=True, exist_ok=True)
    for old in data_dir.glob("*.parquet"):
        old.unlink()
    sheet_dir = out / "docs" / "sheets" / key
    sheet_dir.mkdir(parents=True, exist_ok=True)
    sheets = [Image.new("L", (n_jong * cell, n_jung * cell), 255) for _ in range(n_cho)]

    records, issues = [], []
    for s in job["syllables"]:
        text = s["text"]
        img, clipped = draw_glyph(font, text, size)
        advance = font.getlength(text) / em
        composed = advance <= COMPOSED_MAX_ADVANCE
        in_cmap = all(ord(ch) in cmap for ch in text)
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        rec = {k: s[k] for k in SYLLABLE_KEYS}
        rec.update({
            "font": key,
            "composed": composed,
            "in_cmap": in_cmap,
            "clipped": clipped,
            "advance_em": round(advance, 3),
            "image": {"bytes": buf.getvalue(), "path": f"{key}/{s['id']:05d}.png"},
        })
        records.append(rec)
        small = img if cell == size else img.resize((cell, cell), Image.LANCZOS)
        sheets[s["cho_index"]].paste(small, (s["jong_index"] * cell, s["jung_index"] * cell))
        if clipped or not composed or not in_cmap:
            issues.append({"id": s["id"], "text": text, "codepoints": s["codepoints"],
                           "composed": composed, "in_cmap": in_cmap, "clipped": clipped,
                           "advance_em": round(advance, 3)})

    shard_rows = job["shard_rows"]
    n_shards = max(1, -(-len(records) // shard_rows))
    schema = SCHEMA.with_metadata(hf_metadata())
    for i in range(n_shards):
        chunk = records[i * shard_rows:(i + 1) * shard_rows]
        table = pa.Table.from_pylist(chunk, schema=schema)
        pq.write_table(table, data_dir / f"train-{i:05d}-of-{n_shards:05d}.parquet",
                       compression="zstd")

    for ci, sheet in enumerate(sheets):
        sheet.save(sheet_dir / f"{ci:02d}.png", optimize=True)

    qa_dir = out / "qa"
    qa_dir.mkdir(parents=True, exist_ok=True)
    with open(qa_dir / f"{key}_issues.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["id", "text", "codepoints", "composed",
                                           "in_cmap", "clipped", "advance_em"])
        w.writeheader()
        w.writerows(issues)

    total = len(records)
    return {
        "key": key,
        "total": total,
        "composed": sum(r["composed"] for r in records),
        "in_cmap": sum(r["in_cmap"] for r in records),
        "clipped": sum(r["clipped"] for r in records),
        "issue_ids": [x["id"] for x in issues],
        "shards": n_shards,
    }


# ---------------------------------------------------------------- preview
def make_preview(fonts_dir: Path, out: Path, size: int = 44) -> None:
    label_font = ImageFont.truetype(str(fonts_dir / FONTS[0]["file"]), 20, layout_engine=RAQM)
    fonts = [ImageFont.truetype(str(fonts_dir / f["file"]), size, layout_engine=RAQM)
             for f in FONTS]
    probe = ImageDraw.Draw(Image.new("L", (1, 1)))
    text_w = max(probe.textlength(PREVIEW_TEXT, font=f) for f in fonts)
    row_h, label_w = int(size * 1.8), 340
    img = Image.new("L", (label_w + int(text_w) + 40, row_h * len(FONTS) + 20), 255)
    d = ImageDraw.Draw(img)
    for i, (cfg, f) in enumerate(zip(FONTS, fonts)):
        y = 10 + i * row_h + row_h / 2
        d.text((20, y), cfg["name"], font=label_font, fill=100, anchor="lm")
        d.text((label_w, y), PREVIEW_TEXT, font=f, fill=0, anchor="lm")
    img.save(out / "docs" / "preview.png", optimize=True)


# ------------------------------------------------------------ iPad fonts
def make_ipad_profiles(fonts_dir: Path, out: Path) -> list[dict]:
    """Write one unsigned configuration profile per font (com.apple.font payload).

    Installing a profile on iPadOS/iOS adds the font system-wide, so Old Hangul
    typed with a keyboard such as Tadak can be displayed in apps that let you
    pick a font (Pages, Keynote, Word, GoodNotes, ...).
    """
    ipad_dir = out / "docs" / "ipad"
    ipad_dir.mkdir(parents=True, exist_ok=True)
    made = []
    for cfg in FONTS:
        path = fonts_dir / cfg["file"]
        ns = f"middle-korean-glyphs/{cfg['key']}"
        profile = {
            "PayloadType": "Configuration",
            "PayloadVersion": 1,
            "PayloadIdentifier": f"io.github.middle-korean-glyphs.{cfg['key']}",
            "PayloadUUID": str(uuid.uuid5(uuid.NAMESPACE_URL, ns + "/profile")).upper(),
            "PayloadDisplayName": f"{cfg['name']} (옛한글 Old Hangul font)",
            "PayloadDescription": (
                f"Installs the font {cfg['name']} ({cfg['license']}) so Middle Korean / "
                "Old Hangul text can be displayed as assembled syllables."),
            "PayloadOrganization": "Middle Korean Assembled Glyphs",
            "PayloadRemovalDisallowed": False,
            "PayloadContent": [{
                "PayloadType": "com.apple.font",
                "PayloadVersion": 1,
                "PayloadIdentifier": f"io.github.middle-korean-glyphs.{cfg['key']}.font",
                "PayloadUUID": str(uuid.uuid5(uuid.NAMESPACE_URL, ns + "/font")).upper(),
                "PayloadDisplayName": cfg["name"],
                "Name": cfg["file"],
                "Font": path.read_bytes(),
            }],
        }
        target = ipad_dir / f"{cfg['key']}.mobileconfig"
        target.write_bytes(plistlib.dumps(profile, fmt=plistlib.FMT_XML))

        # Web font copy: Safari pages cannot use profile-installed fonts.
        webfont = out / "docs" / "fonts" / f"{cfg['key']}.woff2"
        webfont.parent.mkdir(parents=True, exist_ok=True)
        tt = TTFont(str(path), fontNumber=0)
        tt.flavor = "woff2"
        tt.save(str(webfont))
        tt.close()

        made.append({"key": cfg["key"], "name": cfg["name"], "license": cfg["license"],
                     "file": f"ipad/{target.name}", "webfont": f"fonts/{webfont.name}",
                     "mb": round(target.stat().st_size / 1e6, 1)})
    return made


# ------------------------------------------------------------------- main
def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fonts-dir", type=Path, default=HERE / "fonts")
    ap.add_argument("--out", type=Path, default=HERE)
    ap.add_argument("--size", type=int, default=64, help="glyph image size in px")
    ap.add_argument("--cell", type=int, default=48, help="sprite-sheet cell size in px")
    ap.add_argument("--shard-rows", type=int, default=10000)
    ap.add_argument("--limit-cho", type=int, default=0,
                    help="debug: only use the first N initials")
    args = ap.parse_args()

    if not features.check("raqm"):
        sys.exit("Pillow has no libraqm support; Old Hangul jamo cannot be composed.")
    missing = [f["file"] for f in FONTS if not (args.fonts_dir / f["file"]).is_file()]
    if missing:
        sys.exit(f"missing fonts in {args.fonts_dir}: {', '.join(missing)}")

    compat = compat_letters()
    cho = resolve("CHOSEONG", CHOSEONG, compat)
    jung = resolve("JUNGSEONG", JUNGSEONG, compat)
    jong = [{"char": "", "name": "NONE", "category": "none", "codepoint": "",
             "display": "∅"}] + resolve("JONGSEONG", JONGSEONG, compat)
    if args.limit_cho:
        cho = cho[:args.limit_cho]
    syllables = build_syllables(cho, jung, jong)
    print(f"{len(cho)} initials x {len(jung)} medials x {len(jong)} finals "
          f"(incl. none) = {len(syllables)} syllables x {len(FONTS)} fonts")

    out = args.out
    (out / "docs").mkdir(parents=True, exist_ok=True)
    with open(out / "syllables.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=SYLLABLE_KEYS)
        w.writeheader()
        w.writerows(syllables)

    jobs = [{
        "font": cfg,
        "font_path": str(args.fonts_dir / cfg["file"]),
        "out": str(out),
        "size": args.size,
        "cell": args.cell,
        "shape": (len(cho), len(jung), len(jong)),
        "shard_rows": args.shard_rows,
        "syllables": syllables,
    } for cfg in FONTS]
    with ProcessPoolExecutor(max_workers=len(FONTS)) as ex:
        results = list(ex.map(render_font, jobs))

    summary = []
    for cfg, res in zip(FONTS, results):
        summary.append({**{k: cfg[k] for k in ("key", "name", "style", "license", "source")},
                        **{k: v for k, v in res.items() if k != "issue_ids"},
                        "issues": len(res["issue_ids"])})
    (out / "qa" / "summary.json").write_text(
        json.dumps({"syllables": len(syllables), "fonts": summary}, indent=2,
                   ensure_ascii=False), encoding="utf-8")

    profiles = make_ipad_profiles(args.fonts_dir, out)
    manifest = {
        "repository": os.environ.get("GITHUB_REPOSITORY", ""),
        "ipad_profiles": profiles,
        "preview_text": PREVIEW_TEXT,
        "image_size": args.size,
        "cell": args.cell,
        "counts": {"choseong": len(cho), "jungseong": len(jung),
                   "jongseong": len(jong) - 1, "syllables": len(syllables),
                   "images": len(syllables) * len(FONTS)},
        "choseong": cho,
        "jungseong": jung,
        "jongseong": jong,
        "fonts": [{**{k: cfg[k] for k in ("key", "name", "style", "license", "source")},
                   "composed": res["composed"], "in_cmap": res["in_cmap"],
                   "clipped": res["clipped"], "total": res["total"],
                   "issues": res["issue_ids"]}
                  for cfg, res in zip(FONTS, results)],
    }
    (out / "docs" / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    shutil.copyfile(HERE / "viewer.html", out / "docs" / "index.html")
    shutil.copyfile(HERE / "ipad.html", out / "docs" / "ipad.html")
    (out / "docs" / ".nojekyll").write_text("", encoding="utf-8")
    make_preview(args.fonts_dir, out)

    print(f"{'font':32} {'composed':>10} {'in cmap':>10} {'clipped':>8}")
    for s in summary:
        print(f"{s['name']:32} {s['composed']:>10} {s['in_cmap']:>10} {s['clipped']:>8}")


if __name__ == "__main__":
    main()
