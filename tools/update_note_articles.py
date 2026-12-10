#!/usr/bin/env python3
"""noteの最新記事を取得して index.html の記事一覧を更新する。

更新箇所:
  - ホーム「note」カラム: 最新記事ボックス（ハイライト）＋ 次の4本のリスト
  - noteタブ「記事一覧」: 直近18本（先頭はハイライト＋「最新記事」バッジ）

使い方: python3 tools/update_note_articles.py
その後、git commit / push は手動（または呼び出し側）で行う。
"""
import html as h
import json
import re
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

CREATOR = "cc_commons"
ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "index.html"
EXT_ICON = '<svg class="ic" viewBox="0 0 24 24" aria-hidden="true"><path d="M15 3h6v6M10 14 21 3M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5"/></svg>'


def fetch_articles(limit=18):
    items = []
    for page in (1, 2, 3):
        req = urllib.request.Request(
            f"https://note.com/api/v2/creators/{CREATOR}/contents?kind=note&page={page}",
            headers={"User-Agent": "Mozilla/5.0"},
        )
        with urllib.request.urlopen(req, timeout=20) as r:
            data = json.load(r)
        items.extend(data["data"]["contents"])
    items.sort(key=lambda c: c.get("publishAt", ""), reverse=True)
    seen, uniq = set(), []
    for c in items:
        if c["key"] in seen:
            continue
        seen.add(c["key"])
        uniq.append(c)
    return uniq[:limit]


def url_of(c):
    return f"https://note.com/{CREATOR}/n/{c['key']}"


def full_date(c):
    d = datetime.fromisoformat(c["publishAt"])
    return f"{d.year}年{d.month}月{d.day}日"


def short_date(c):
    d = datetime.fromisoformat(c["publishAt"])
    return f"{d.month}月{d.day}日"


def home_block(arts):
    top, rest = arts[0], arts[1:5]
    box = (
        '<div class="latest">\n'
        f'<div class="latest-top"><span class="latest-date">{full_date(top)}</span>'
        '<span class="badge">最新記事</span></div>\n'
        f'<p class="latest-article-title"><a href="{url_of(top)}" target="_blank" rel="noopener">{h.escape(top["name"])}</a></p>\n'
        f'<div class="latest-actions"><a class="btn primary sm" href="{url_of(top)}" target="_blank" rel="noopener">記事を読む</a></div>\n'
        "</div>\n"
        '<ul class="article-list">\n'
        + "\n".join(
            f'<li><a href="{url_of(c)}" target="_blank" rel="noopener">'
            f'<span class="article-date">{short_date(c)}</span>'
            f'<span class="article-title">{h.escape(c["name"])}</span></a></li>'
            for c in rest
        )
        + "\n</ul>"
    )
    return box


def note_rows(arts):
    rows = []
    for i, c in enumerate(arts):
        cls = ' class="is-latest"' if i == 0 else ""
        badge = '<span class="badge">最新記事</span>' if i == 0 else ""
        rows.append(
            f"<li{cls}>\n"
            f'<span class="issue-main"><span class="issue-date">{full_date(c)}</span>{badge}'
            f'<a href="{url_of(c)}" target="_blank" rel="noopener">{h.escape(c["name"])}</a></span>\n'
            f'<a class="btn sm" href="{url_of(c)}" target="_blank" rel="noopener">読む{EXT_ICON}</a>\n'
            "</li>"
        )
    return "\n".join(rows)


def main():
    arts = fetch_articles()
    if not arts:
        print("記事が取得できませんでした", file=sys.stderr)
        return 1
    s = INDEX.read_text(encoding="utf-8")

    # ホーム: <div class="latest"> 〜 </ul>(article-list) を置換
    pat_home = re.compile(r'<div class="latest">\n.*?\n</ul>', re.S)
    s2, n = pat_home.subn(home_block(arts).replace("\\", "\\\\"), s, count=1)
    if n != 1:
        print("ホーム側の置換に失敗しました", file=sys.stderr)
        return 1
    s = s2

    # noteタブ: <ul class="issue-list">（id無し）の中身を置換
    pat_note = re.compile(r'(<ul class="issue-list">\n).*?(\n</ul>)', re.S)
    s2, n = pat_note.subn(lambda m: m.group(1) + note_rows(arts) + m.group(2), s, count=1)
    if n != 1:
        print("noteタブ側の置換に失敗しました", file=sys.stderr)
        return 1
    s = s2

    INDEX.write_text(s, encoding="utf-8")
    print(f"更新完了: 最新記事 {full_date(arts[0])}「{arts[0]['name']}」ほか {len(arts)} 本")
    return 0


if __name__ == "__main__":
    sys.exit(main())
