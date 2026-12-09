#!/usr/bin/env python3
"""[CCC] Weekly news letter の号一覧を Google Drive から自動生成し、
index.html のマーカー間を差し替えて GitHub へ push する。

使い方:
  python3 tools/update_issues.py                  # published_through.txt の日付まで掲載
  python3 tools/update_issues.py --through 20261211  # 掲載上限日を更新して生成
  python3 tools/update_issues.py --dry-run        # 生成結果を表示するだけ
  python3 tools/update_issues.py --no-push        # コミットまでで push しない

掲載ルール:
  - Drive上の号ドキュメント（新名 "[CCC] Weekly news letter - YYYYMMDD" /
    旧名 "キャリコン関連ニュース YYYY年M月D日号"）を日付の新しい順に並べる
  - published_through.txt の日付より後の号は載せない（送信前の下書きを公開しないため）
  - 音声版は Podcast フォルダ内の音声ファイルと日付で対応づける
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
INDEX = REPO / "index.html"
STATE = REPO / "tools" / "published_through.txt"
CLI = "/opt/hatch/bin/hatch_gws_cli"

MAILMAG_FOLDER = "1bBHk4gXtPCOytZXQP7KHJXSqCBA2zDOr"   # メルマガ-[CCC] Weekly news letter
MAILMAG_OLD = "1e3N3iFjQZQSHFBvg-KXmZyWRxLjV4j9f"      # その _old
PODCAST_FOLDER = "1GEOpN__4kGRtO_jyK0rM_ZG4nBPvUuEj"    # Podcast-[CCC] Weekly news letter
PODCAST_OLD = "1OlDhbMuZ9rXwpDiCyaHYe0tnjOQULs3w"       # その _old

START = "<!-- CCC_ISSUES_START -->"
END = "<!-- CCC_ISSUES_END -->"
TRIAL_DATE = "20261102"  # おためし号


def drive_list(q):
    out = subprocess.run(
        [CLI, "drive", "files", "list", "--params",
         json.dumps({"q": q, "pageSize": 100,
                     "fields": "files(id,name,mimeType)"})],
        capture_output=True, text=True, check=True)
    return json.loads(out.stdout).get("files", [])


def extract_date(name):
    m = re.search(r"(20\d{2})(\d{2})(\d{2})", name)
    if m:
        return "".join(m.groups())
    m = re.search(r"(20\d{2})年(\d{1,2})月(\d{1,2})日", name)
    if m:
        y, mo, d = m.groups()
        return f"{y}{int(mo):02d}{int(d):02d}"
    return None


def collect_docs():
    docs = {}
    files = drive_list("name contains '[CCC] Weekly news letter -' and trashed=false")
    files += drive_list(f"'{MAILMAG_FOLDER}' in parents and trashed=false")
    files += drive_list(f"'{MAILMAG_OLD}' in parents and trashed=false")
    for f in files:
        if f.get("mimeType") != "application/vnd.google-apps.document":
            continue
        name = f.get("name", "")
        if "Weekly news letter" not in name and "キャリコン関連ニュース" not in name:
            continue
        date = extract_date(name)
        if date and date not in docs:  # 本フォルダ側を優先し、_old で上書きしない
            docs[date] = f["id"]
    return docs


def collect_audio():
    audio = {}
    files = drive_list(f"'{PODCAST_FOLDER}' in parents and trashed=false")
    files += drive_list(f"'{PODCAST_OLD}' in parents and trashed=false")
    for f in files:
        if not f.get("mimeType", "").startswith("audio/"):
            continue
        date = extract_date(f.get("name", ""))
        if date and date not in audio:  # 本フォルダ側を優先し、_old で上書きしない
            audio[date] = f["id"]
    return audio


def render(docs, audio, through):
    rows = []
    for date in sorted(docs, reverse=True):
        if date > through:
            continue
        label = f"{date}おためし号" if date == TRIAL_DATE else f"{date}号"
        doc_url = f"https://docs.google.com/document/d/{docs[date]}/edit?usp=drive_link"
        lines = [
            '<div class="issue" role="listitem">',
            f'<div class="issue-date">{label}</div>',
            '<div class="issue-actions">',
            f'<a class="mini-btn" href="{doc_url}" target="_blank" rel="noopener">読む ↗</a>',
        ]
        if date in audio:
            audio_url = f"https://drive.google.com/file/d/{audio[date]}/view?usp=drive_link"
            lines.append(
                f'<a class="mini-btn audio" href="{audio_url}" target="_blank" rel="noopener">音声版 ↗</a>')
        lines += ["</div>", "</div>"]
        rows.append("\n".join(lines))
    body = "\n".join(rows)
    return f'<div class="issues" role="list" aria-label="各号一覧">\n{body}\n</div>'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--through", help="掲載上限日 YYYYMMDD（stateファイルも更新）")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--no-push", action="store_true")
    args = ap.parse_args()

    if args.through:
        if not re.fullmatch(r"20\d{6}", args.through):
            sys.exit("--through は YYYYMMDD で指定してください")
        STATE.write_text(args.through + "\n", encoding="utf-8")
    through = STATE.read_text(encoding="utf-8").strip()

    docs = collect_docs()
    audio = collect_audio()
    block = render(docs, audio, through)

    html = INDEX.read_text(encoding="utf-8")
    if START not in html or END not in html:
        sys.exit("index.html にマーカーがありません")
    new_html = re.sub(re.escape(START) + r".*?" + re.escape(END),
                      START + "\n" + block + "\n" + END, html, flags=re.S)

    listed = [d for d in sorted(docs, reverse=True) if d <= through]
    print(f"掲載対象（〜{through}）: {', '.join(listed) if listed else 'なし'}")

    if args.dry_run:
        print(block)
        return
    if new_html == html and not args.through:
        print("変更なし")
        return
    INDEX.write_text(new_html, encoding="utf-8")

    def git(*a):
        subprocess.run(["git", "-C", str(REPO), *a], check=True)

    # コミット用IDが未設定なら、このリポジトリ限りの設定を補う
    for key, val in (("user.name", "hidetomatsui-dev"),
                     ("user.email", "hideto.matsui@gmail.com")):
        cur = subprocess.run(["git", "-C", str(REPO), "config", "--get", key],
                             capture_output=True, text=True)
        if cur.returncode != 0:
            git("config", key, val)

    git("add", "index.html", "tools/published_through.txt")
    staged = subprocess.run(["git", "-C", str(REPO), "diff", "--cached", "--quiet"])
    if staged.returncode == 0:
        print("コミットする変更なし")
        return
    git("commit", "-q", "-m", f"号一覧を自動更新（〜{through}号）")
    if args.no_push:
        print("コミット済み（pushはしていません）")
    else:
        git("push", "-q", "origin", "main")
        print("push完了")


if __name__ == "__main__":
    main()
