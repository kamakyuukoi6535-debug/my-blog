#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""
make_ogp.py --- ブログ「昭和44年男」のSNSカード画像（1200x630）を作る

使い方:
    python make_ogp.py showa-september-04
    python make_ogp.py showa-september-04 --force     # 既存を上書き
    python make_ogp.py --all                          # 画像が無い/縦長の記事を全部作る
    python make_ogp.py --all --strict                 # 1200x630でないものを全部作り直す

記事の front matter（title / description / categories）を読んで、
static/images/{slug}-ogp.jpg を生成します。

必要なもの:
    pip install pillow
    Windows標準フォント（游ゴシック）を使います。
"""

# Windowsのコマンドプロンプトでも日本語が化けないようにする
import io as _io
import sys as _sys
if _sys.platform == "win32":
    try:
        _sys.stdout = _io.TextIOWrapper(_sys.stdout.buffer, encoding="utf-8", errors="replace")
        _sys.stderr = _io.TextIOWrapper(_sys.stderr.buffer, encoding="utf-8", errors="replace")
    except Exception:
        pass


import argparse
import glob
import os
import re
import sys

from PIL import Image, ImageDraw, ImageFont

# スクリプトの1つ上（リポジトリのルート）を基準にする
BLOG = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_BOLD = "C:/Windows/Fonts/YuGothB.ttc"
FONT_REG = "C:/Windows/Fonts/YuGothR.ttc"

W, H = 1200, 630

# カテゴリ -> (背景色, アクセント色, 説明文の色)
PALETTE = {
    "昭和の今日は何があった日？": ((26, 36, 56), (214, 178, 110), (198, 206, 220)),
    "お金と暮らし":               ((22, 48, 38), (206, 186, 120), (196, 212, 200)),
    "走って・ぶら下がって・考えた": ((30, 44, 52), (198, 190, 140), (192, 204, 210)),
    "昭和の記憶":                 ((44, 34, 32), (216, 184, 126), (212, 202, 196)),
}
DEFAULT = ((34, 32, 36), (210, 182, 124), (204, 202, 208))


def font(path, size):
    return ImageFont.truetype(path, size)


def read_front_matter(path):
    """YAML(---) と TOML(+++) の両方に対応して title/description/categories を取り出す"""
    raw = open(path, encoding="utf-8", errors="replace").read()
    head = raw[:3000]

    def get(key):
        m = re.search(r"^%s\s*[:=]\s*['\"](.+?)['\"]\s*$" % key, head, re.M)
        return m.group(1) if m else ""

    m = re.search(r"^categories\s*[:=]\s*\[?\s*['\"]([^'\"\]]+)", head, re.M)
    return get("title"), get("description"), (m.group(1) if m else "")


# 日付に紐づかない連載（タイトル末尾の「｜連載名」をラベルに回す）
SERIES = ["いまも残る昭和なモノ"]


def series_of(title):
    for s in SERIES:
        if "｜" + s in title:
            return s
    return ""


def clean_title(t):
    """表示用にタイトルから連載名や日付の接頭辞を落とす"""
    t = re.sub(r"^【昭和の今日は何があった日？】\s*", "", t)
    t = re.sub(r"｜昭和の今日は何があった日？.*$", "", t)
    for s in SERIES:
        t = re.sub(r"｜%s.*$" % re.escape(s), "", t)
    t = re.sub(r"^昭和の今日は何があった日？\s*[～~](.+?)[～~]\s*", "", t)
    t = re.sub(r"^\d{1,2}月\d{1,2}日\s*[─―—–\-]{1,2}\s*", "", t)
    t = re.sub(r"^昭和\d+年\d{1,2}月\d{1,2}日\s*[─―—–\-]{1,2}\s*", "", t)
    return t.strip()


def date_label(title):
    m = re.search(r"(\d{1,2})月(\d{1,2})日", title)
    return "%d月%d日" % (int(m.group(1)), int(m.group(2))) if m else ""


OPEN_BRACKETS = "『「（【〈《［"
CLOSE_PUNCT = "』」）】〉》］、。？！・…ー"
BREAK_AFTER = "、。」』？！…　"


def _wrap_part(draw, text, fnt, max_width, prefer_comma=False, keep_digits=False):
    """1文字ずつ幅を測って折り返す。「──」は分けず、閉じ括弧や句読点は行頭に置かない。
    prefer_comma なら、行の後半にある読点や閉じ括弧（、」』？！）の直後で改行する（タイトル用）"""
    lines, cur = [], ""
    for tok in re.findall(r"──|.", text):
        if draw.textlength(cur + tok, font=fnt) > max_width and cur:
            if tok[0] in CLOSE_PUNCT:  # 行頭禁則：前の行にぶら下げる
                cur += tok
                continue
            k = max(cur.rfind(c) for c in BREAK_AFTER) if prefer_comma else -1
            if k >= len(cur) * 0.4 and k < len(cur) - 1:  # 読点や閉じ括弧の直後で区切る
                lines.append(cur[:k + 1])
                cur = cur[k + 1:] + tok
                continue
            carry = ""
            while cur and cur[-1] in OPEN_BRACKETS:  # 行末禁則：開き括弧は次の行へ
                carry, cur = cur[-1] + carry, cur[:-1]
            # 数字と単位（5万円、1945年など）の間や、カンマ・小数点を含む数字（34,060円、1.5％など）の
            # 途中では改行しない：末尾の数字をまるごと次の行へ（タイトル・説明文）
            if (prefer_comma or keep_digits) and (tok[0].isdigit() or tok in ",." or cur[-1:].isdigit()):
                while len(cur) > 1 and (cur[-1].isdigit() or (cur[-1] in ",." and cur[-2].isdigit())):
                    carry, cur = cur[-1] + carry, cur[:-1]
            lines.append(cur)
            cur = carry + tok
        else:
            cur += tok
    if cur:
        lines.append(cur)
    # 最後の行が1〜3文字だけになったら、前の行の読点や閉じ括弧の直後から送り直す（タイトル用）
    if prefer_comma and len(lines) >= 2 and len(lines[-1]) <= 3:
        prev = lines[-2]
        k = max(prev.rfind(c) for c in BREAK_AFTER)
        if 0 < k < len(prev) - 1 and draw.textlength(prev[k + 1:] + lines[-1], font=fnt) <= max_width:
            lines[-2:] = [prev[:k + 1], prev[k + 1:] + lines[-1]]
    return lines


def wrap(draw, text, fnt, max_width, split_dash=False, keep_digits=False):
    """日本語向けの折り返し。split_dash なら「──」の手前で改行する（タイトル用）"""
    i = text.find("──") if split_dash else -1
    if i > 0:
        return (_wrap_part(draw, text[:i], fnt, max_width, split_dash)
                + _wrap_part(draw, text[i:], fnt, max_width, split_dash))
    return _wrap_part(draw, text, fnt, max_width, split_dash, keep_digits)


def build(slug, title, desc, category, out_path):
    bg, accent, sub = PALETTE.get(category, DEFAULT)
    im = Image.new("RGB", (W, H), bg)
    d = ImageDraw.Draw(im)

    # 左端の帯
    d.rectangle([0, 0, 14, H], fill=accent)

    # 上のラベル
    ds = date_label(title)
    if category == "昭和の今日は何があった日？" and ds:
        kicker = "【昭和の今日は何があった日？】%s" % ds
    elif series_of(title):
        kicker = "【%s】" % series_of(title)
    else:
        kicker = category or "昭和44年男"
    d.text((60, 76), kicker, font=font(FONT_REG, 26), fill=accent)

    # タイトル（3行に収まるまでサイズを落とす）
    disp = clean_title(title)
    size = 56
    lines = wrap(d, disp, font(FONT_BOLD, size), 1050, split_dash=True)
    while len(lines) > 3 and size > 38:
        size -= 4
        lines = wrap(d, disp, font(FONT_BOLD, size), 1050, split_dash=True)
    lines = lines[:3]

    y = 132
    for line in lines:
        d.text((60, y), line, font=font(FONT_BOLD, size), fill=(252, 250, 248))
        y += size + 22

    # 横線
    divider_y = max(y + 26, 340)
    d.line([(60, divider_y), (860, divider_y)],
           fill=tuple(int(c * 0.55 + 60) for c in bg), width=1)

    # 説明文（2行まで、切れたら…）
    all_lines = wrap(d, desc, font(FONT_REG, 25), 1040, keep_digits=True)
    dl = all_lines[:2]
    if len(all_lines) > 2 and dl:
        last = dl[-1]
        k = max(last.rfind("。"), last.rfind("、"))
        # 句読点の後ろに1〜3文字だけ残るとき（「U…」など）は、句読点の直後で切る
        dl[-1] = (last[:k + 1] if 0 < k and len(last) - k - 1 <= 3 else last[:-1]) + "…"
    yy = divider_y + 40
    for line in dl:
        d.text((60, yy), line, font=font(FONT_REG, 25), fill=sub)
        yy += 40

    # フッター
    d.text((60, H - 74), "昭和44年男 showa44man.com",
           font=font(FONT_REG, 26), fill=tuple(int(c * 0.6 + 90) for c in sub))

    im.save(out_path, quality=92)
    return out_path


def needs_ogp(post_path, strict=False):
    """images が無い/縦長なら True。strict なら 1200x630 でないもの全部 True"""
    head = open(post_path, encoding="utf-8", errors="replace").read()[:3000]
    m = re.search(r"^images\s*[:=]\s*\[?\s*['\"]([^'\"\]]+)", head, re.M)
    if not m:
        return True
    p = os.path.join(BLOG, "static") + m.group(1).strip().replace("/", os.sep)
    if not os.path.exists(p):
        return True
    w, h = Image.open(p).size
    if strict:
        return (w, h) != (1200, 630)
    return (w / h) < 1.4


def set_images_field(post_path, image_url):
    raw = open(post_path, encoding="utf-8").read()
    toml = raw.lstrip().startswith("+++")
    delim = "+++" if toml else "---"
    first = raw.index(delim)
    second = raw.index("\n" + delim, first + 3)
    head, rest = raw[first + 3:second], raw[second:]
    newline = ('images = ["%s"]' if toml else 'images: ["%s"]') % image_url
    if re.search(r"^images\s*[:=]", head, re.M):
        head = re.sub(r"^images\s*[:=].*$", newline, head, count=1, flags=re.M)
    else:
        head = head.rstrip("\n") + "\n" + newline + "\n"
    open(post_path, "w", encoding="utf-8").write(raw[:first + 3] + head + rest)


def process(slug, force=False, quiet=False):
    post = os.path.join(BLOG, "content", "posts", slug + ".md")
    if not os.path.exists(post):
        print("記事が見つかりません: %s" % post)
        return False
    # すでに 1200x630 のカード画像が指定されていれば触らない
    if not force and not needs_ogp(post, strict=True):
        if not quiet:
            print("すでに1200x630のカード画像があります（--force で作り直し）: %s" % slug)
        return True
    out = os.path.join(BLOG, "static", "images", slug + "-ogp.jpg")
    if os.path.exists(out) and not force:
        if not quiet:
            print("既にあります（--force で上書き）: %s" % out)
        return True
    title, desc, cat = read_front_matter(post)
    if not title:
        print("titleが読めません: %s" % slug)
        return False
    build(slug, title, desc, cat, out)
    set_images_field(post, "/images/%s-ogp.jpg" % slug)
    print("作成: %s" % out)
    return True


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("slug", nargs="?", help="記事のファイル名（.md なし）")
    ap.add_argument("--all", action="store_true", help="OGPが無い/縦長の記事を全部作る")
    ap.add_argument("--strict", action="store_true",
                    help="--all と併用。1200x630 でないものを全部作り直す")
    ap.add_argument("--force", action="store_true", help="既存を上書きする")
    args = ap.parse_args()

    if args.all:
        made = 0
        for p in sorted(glob.glob(os.path.join(BLOG, "content", "posts", "*.md"))):
            slug = os.path.basename(p)[:-3]
            if needs_ogp(p, strict=args.strict):
                if process(slug, force=True, quiet=True):
                    made += 1
        print("\n%d本にSNSカード画像を作りました。" % made)
        return

    if not args.slug:
        ap.print_help()
        sys.exit(1)
    process(args.slug, force=args.force)


if __name__ == "__main__":
    main()
