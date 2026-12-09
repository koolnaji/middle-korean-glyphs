---
license: cc-by-4.0
language:
  - ko
  - okm
pretty_name: Middle Korean Assembled Glyphs
size_categories:
  - 100K<n<1M
task_categories:
  - image-classification
tags:
  - hangul
  - old-hangul
  - middle-korean
  - 옛한글
  - 중세국어
  - glyphs
  - fonts
configs:
  - config_name: noto_sans_kr
    data_files: data/noto_sans_kr/*.parquet
  - config_name: noto_serif_kr
    data_files: data/noto_serif_kr/*.parquet
  - config_name: nanum_barun_gothic_yethangul
    data_files: data/nanum_barun_gothic_yethangul/*.parquet
  - config_name: nanum_myeongjo_yethangul
    data_files: data/nanum_myeongjo_yethangul/*.parquet
  - config_name: un_jamo_batang
    data_files: data/un_jamo_batang/*.parquet
---

# Middle Korean Assembled Glyphs (중세국어 옛한글 음절 글리프)

Every syllable that can be assembled from the jamo inventory of 15th–16th
century Middle Korean, rendered as glyph images in five fonts.

- **41** initials × **30** medials × **34** finals (33 + none) = **41,820 syllables**
- **5 fonts** → **209,100** 64×64 grayscale PNG images
- Browse online: **[koolnaji.github.io/middle-korean-glyphs](https://koolnaji.github.io/middle-korean-glyphs/)**
- **On iPad:** install any of the five fonts as a profile and type with
  [Tadak (타닥)](https://apps.apple.com/app/id6775452099); see
  [Using on iPad](#using-on-ipad-with-tadak)

![Opening of the Hunminjeongeum eonhae in the five fonts](docs/preview.png)

The syllables are combinatorial: every initial with every medial and every
final, whether or not the syllable is attested in a text. Each one is stored
as a sequence of Unicode conjoining jamo (U+1100–U+11FF, U+A960–U+A97F,
U+D7B0–U+D7FF) and rendered by HarfBuzz (through Pillow + libraqm), which
composes the jamo with each font's OpenType `ljmo`/`vjmo`/`tjmo` features.

## Jamo inventory

**Initials (41)**

| Group | Jamo |
|---|---|
| Basic 17 (Hunminjeongeum) | ㄱ ㅋ ㆁ ㄷ ㅌ ㄴ ㅂ ㅍ ㅁ ㅈ ㅊ ㅅ ㆆ ㅎ ㅇ ㄹ ㅿ |
| Doubled (각자병서) | ㄲ ㄸ ㅃ ㅆ ㅉ ㆅ ㆀ ㅥ |
| Light (연서) | ㅸ ㅹ ㅱ ㆄ ᄛ |
| Clusters (합용병서) | ㅺ ㅻ ㅼ ㅽ ㅲ ㅳ ㅄ ㅶ ㅷ ㅴ ㅵ |

**Medials (30)**

| Group | Jamo |
|---|---|
| Basic 11 | ㆍ ㅡ ㅣ ㅗ ㅏ ㅜ ㅓ ㅛ ㅑ ㅠ ㅕ |
| Two-letter (이자 합용) | ㅘ ㅝ ㆇ ㆊ |
| One letter + ㅣ | ㆎ ㅢ ㅚ ㅐ ㅟ ㅔ ㆉ ㅒ ㆌ ㅖ |
| Two letters + ㅣ | ㅙ ㅞ ㆈ ㆋ |
| Other | ᆢ (쌍아래아) |

**Finals (33 + none)**

| Group | Jamo |
|---|---|
| Eight finals (8종성) | ㄱ ㆁ ㄷ ㄴ ㅂ ㅁ ㅅ ㄹ |
| Other single (종성부용초성) | ㅇ ㅈ ㅊ ㅋ ㅌ ㅍ ㅎ ㅿ ㆆ ㅱ ㅸ |
| Clusters | ㄳ ㅧ ㅨ ㄺ ㅩ ㄻ ㄼ ㄽ ㅬ ㅭ ㅯ ㅄ ㆂ ㆃ |

Compatibility jamo are shown above for readability; the data uses the
conjoining forms. Jamo used only for transcribing Chinese (치두음/정치음
ᄼ ᄽ ᄾ ᄿ ᅎ ᅏ ᅐ ᅑ ᅔ ᅕ) and tone marks (방점 〮 〯) are not included. The
inventory is defined at the top of [`build_dataset.py`](build_dataset.py);
edit it and the workflow rebuilds everything.

## Fonts

| Config | Font | Style | License | Source |
|---|---|---|---|---|
| `noto_sans_kr` | Noto Sans KR (CJK SubsetOTF) | sans | OFL-1.1 | [notofonts/noto-cjk](https://github.com/notofonts/noto-cjk) |
| `noto_serif_kr` | Noto Serif KR (CJK SubsetOTF) | serif | OFL-1.1 | [notofonts/noto-cjk](https://github.com/notofonts/noto-cjk) |
| `nanum_barun_gothic_yethangul` | 나눔바른고딕 옛한글 | sans | OFL-1.1 | [Naver](https://hangeul.naver.com/font) |
| `nanum_myeongjo_yethangul` | 나눔명조 옛한글 | serif | OFL-1.1 | [Naver](https://hangeul.naver.com/font) |
| `un_jamo_batang` | 은자모바탕 UnJamoBatang | serif | GPL-2.0 | [Un fonts](https://kldp.net/unfonts/) (Debian `fonts-unfonts-extra`) |

The fonts are downloaded at build time and are not stored in this repository.

## Files

```
syllables.csv                       one row per syllable (shared by all fonts)
data/<config>/train-*.parquet       images + metadata, one folder per font
qa/summary.json                     per-font composition statistics
qa/<config>_issues.csv              syllables a font failed to compose, lacks, or clipped
docs/                               the online browser (GitHub Pages)
docs/sheets/<config>/<NN>.png       one sprite sheet per initial: rows = medials, columns = finals
docs/ipad/<config>.mobileconfig     iPadOS/iOS font profile for each font
docs/fonts/<config>.woff2           web font copies used by the online pages
```

## Using on iPad with Tadak

iPadOS ships no font that assembles Old Hangul jamo, so text typed with an Old
Hangul keyboard shows up as loose jamo. The build turns each of the five fonts
into an installable configuration profile:

1. On the iPad, open **[koolnaji.github.io/middle-korean-glyphs/ipad.html](https://koolnaji.github.io/middle-korean-glyphs/ipad.html)**
   in Safari and download a font profile.
2. Settings → Profile Downloaded (다운로드된 프로파일) → Install. The profile is
   unsigned (“Not Verified”) and contains only the font.
3. Install [Tadak (타닥)](https://apps.apple.com/app/id6775452099) and pick an Old
   Hangul layout (두벌식 옛한글, 세벌식 3-2015 옛한글, 신세벌식 P2 옛한글, 세모이 옛한글).
4. Choose the installed font in any app with a font menu (Pages, Keynote, Word,
   GoodNotes, …).

Tadak writes standard Unicode conjoining jamo, the same encoding as the `text`
column, so typed text can be matched against the dataset directly. The
`ipad.html` page has a test box that renders what you type in each font and
links every recognised syllable to its glyph images. Apps that do not offer a
font menu (for example Notes or Messages) keep using the system font.

### Columns

| Column | Description |
|---|---|
| `id` | Syllable id, `(cho_index × 30 + jung_index) × 34 + jong_index`; the same across fonts |
| `font` | Font config name |
| `text` | The syllable as conjoining jamo (2 or 3 code points) |
| `codepoints` | e.g. `U+1109 U+119E U+11AF` |
| `choseong`, `jungseong`, `jongseong` | Each jamo (`jongseong` is empty when there is no final) |
| `*_name` | Unicode name suffix, e.g. `PANSIOS`, `ARAEA-I`, `NONE` |
| `*_category` | Group from the inventory tables above |
| `cho_index`, `jung_index`, `jong_index` | Position in the inventory (final 0 = none) |
| `modern_precomposed` | The precomposed U+AC00–D7A3 syllable when one exists, else empty |
| `composed` | The font composed the jamo into one syllable block (advance ≤ 1.3 em) |
| `in_cmap` | The font has all of the syllable's jamo |
| `clipped` | The ink box was larger than the image |
| `advance_em` | Shaped advance width in em |
| `image` | `{bytes, path}`: a 64×64 grayscale PNG, black on white |

Glyphs are drawn at a fixed font size (0.8 × image size) and centred on their
ink box, so relative size is preserved within a font. Filter on `composed`
and `in_cmap` before training if you need clean samples only.

## Loading

```python
import pandas as pd, io
from PIL import Image

df = pd.read_parquet("data/noto_serif_kr")
row = df[df.text == "ᄉᆞᆯ"].iloc[0]      # ᄉᆞᆯ
Image.open(io.BytesIO(row.image["bytes"])).show()
```

```python
from datasets import load_dataset

ds = load_dataset("koolnaji/middle-korean-glyphs", "nanum_myeongjo_yethangul")  # after pushing to the Hub
# or straight from this repo:
ds = load_dataset("parquet", data_files="data/un_jamo_batang/*.parquet", split="train")
```

## Rebuilding

The **Build dataset** GitHub Actions workflow downloads the fonts, runs
`build_dataset.py` and commits the outputs. It runs on any change to the
script, the viewer or the workflow, or by hand from the Actions tab. Locally:

```bash
pip install -r requirements.txt     # Pillow must have libraqm (check: python -c "from PIL import features; print(features.check('raqm'))")
python build_dataset.py --fonts-dir fonts --out .
```

Options: `--size` (image px, default 64), `--cell` (sprite cell px, default
48), `--shard-rows` (default 10000), `--limit-cho N` (quick test run).

## License

Rendered data: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
Code: MIT. Each font keeps its own license (above).
