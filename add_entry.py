#!/usr/bin/env python3
"""
Safely add a new daily entry to the 2026+ diary and publish it to GitHub Pages.

Creates a dedicated page for the full write-up (docs/YYYY-MM-DD.html) and adds
a clickable date with a brief 1-2 line preview to the top of docs/2026plus.html.

Default mode reads directly from your Mac clipboard (no length limit):
    1. Copy your finished entry (Cmd + C) from Pages, Notes, Word, etc.
    2. Run: ~/Documents/GitHub/mahawarg/add_entry.py
    3. Accept or customize the 1-2 line preview, review, and press y to publish.

Other modes:
    ./add_entry.py path/to/entry.txt     # Read from a plain text / Markdown file
    ./add_entry.py --edit                # Write/paste in TextEdit, save & close
    ./add_entry.py --date 2027-01-01     # Backdate an entry
"""

import argparse
import datetime
import html
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent
DOCS_DIR = REPO_DIR / "docs"
DIARY_INDEX = DOCS_DIR / "2026plus.html"
MARKER = "<!-- ENTRIES_START -->"


def run_git(args: list[str], check: bool = True) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args],
        cwd=REPO_DIR,
        text=True,
        capture_output=True,
        check=check,
    )


def get_pages_base_url() -> str:
    """Derive the GitHub Pages base URL from the git remote, if available."""
    res = run_git(["config", "--get", "remote.origin.url"], check=False)
    remote = res.stdout.strip()
    m = re.search(r"github\.com[:/]([^/]+)/([^/.]+)", remote)
    if not m:
        return ""
    owner, repo = m.group(1).lower(), m.group(2)
    return f"https://{owner}.github.io/{repo}"


def make_unique_slug(date_str: str) -> str:
    slug = date_str
    counter = 2
    while (DOCS_DIR / f"{slug}.html").exists():
        slug = f"{date_str}-{counter}"
        counter += 1
    return slug


def make_auto_preview(raw_text: str, max_chars: int = 200) -> str:
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    first_block = re.split(r"\n\s*\n", normalized)[0]
    first_block = " ".join(first_block.split())
    if len(first_block) <= max_chars:
        return first_block
    cut = first_block[:max_chars].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{cut}..."


def format_paragraphs(raw_text: str) -> str:
    normalized = raw_text.replace("\r\n", "\n").replace("\r", "\n").strip()
    blocks = [b.strip() for b in re.split(r"\n\s*\n", normalized) if b.strip()]
    formatted = []
    for block in blocks:
        lines = [html.escape(line.strip()) for line in block.splitlines() if line.strip()]
        joined = "<br>\n      ".join(lines)
        formatted.append(f"    <p>\n      {joined}\n    </p>")
    return "\n".join(formatted)


def build_entry_page(display_date: str, preview_text: str, raw_text: str) -> str:
    safe_date = html.escape(display_date)
    safe_preview = html.escape(preview_text, quote=True)
    paragraphs = format_paragraphs(raw_text)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{safe_date} | 2026+</title>
  <meta property="og:title" content="{safe_date} | 2026+">
  <meta property="og:description" content="{safe_preview}">
  <link rel="stylesheet" href="css/style.css">
</head>
<body>
  <header>
    <h1><a href="index.html" style="color: inherit; text-decoration: none;">Mahawar G</a></h1>
    <nav class="site-nav">
      <a href="index.html">Posts</a>
      <a href="2026plus.html" class="active">2026+</a>
    </nav>
  </header>

  <main>
    <h1>{safe_date}</h1>

{paragraphs}

    <p class="back-link"><a href="2026plus.html">&larr; Back to 2026+</a></p>
  </main>

  <footer>
    <div id="license-container"></div>
  </footer>
  <script src="license.js"></script>
</body>
</html>
"""


def build_index_card(slug: str, display_date: str, preview_text: str) -> str:
    safe_date = html.escape(display_date)
    safe_preview = html.escape(preview_text)
    return (
        f'    <div class="post diary-entry">\n'
        f'      <h3 class="post-title"><a href="{slug}.html">{safe_date}</a></h3>\n'
        f'      <p>\n'
        f'        {safe_preview}\n'
        f'      </p>\n'
        f'    </div>'
    )


def read_clipboard() -> str:
    res = subprocess.run(["pbpaste"], text=True, capture_output=True, check=False)
    return res.stdout if res.returncode == 0 else ""


def copy_to_clipboard(text: str) -> bool:
    try:
        subprocess.run(["pbcopy"], input=text, text=True, check=True)
        return True
    except Exception:
        return False


def read_via_textedit() -> str:
    with tempfile.NamedTemporaryFile(
        mode="w+", suffix=".txt", prefix="2026plus_entry_", delete=False, encoding="utf-8"
    ) as tmp:
        tmp_path = Path(tmp.name)
    try:
        print("Opening TextEdit... Paste or write your entry, then save (Cmd+S) and quit TextEdit (Cmd+Q).")
        subprocess.run(["open", "-W", "-a", "TextEdit", str(tmp_path)], check=False)
        return tmp_path.read_text(encoding="utf-8")
    finally:
        tmp_path.unlink(missing_ok=True)


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Add a new daily entry to 2026+ (reads from your Mac clipboard by default)."
    )
    parser.add_argument(
        "file",
        nargs="?",
        help="Optional path to a plain text or Markdown file containing your entry.",
    )
    parser.add_argument(
        "--edit",
        action="store_true",
        help="Open TextEdit to write or paste your entry (no length limit).",
    )
    parser.add_argument(
        "--date",
        help="Optional date in YYYY-MM-DD format (defaults to today).",
    )
    args = parser.parse_args()

    if args.date:
        try:
            entry_date = datetime.date.fromisoformat(args.date)
        except ValueError:
            print("Error: --date must be in YYYY-MM-DD format (e.g., 2027-01-01).")
            return 1
    else:
        entry_date = datetime.date.today()

    if not DIARY_INDEX.exists():
        print(f"Error: Could not find {DIARY_INDEX}")
        return 1

    content = DIARY_INDEX.read_text(encoding="utf-8")
    if MARKER not in content:
        print(f"Error: Could not find {MARKER} in {DIARY_INDEX.name}.")
        return 1

    date_iso = entry_date.isoformat()
    display_date = entry_date.strftime("%B %-d, %Y")

    if args.file:
        src_path = Path(args.file).expanduser()
        if not src_path.is_file():
            print(f"Error: File not found: {src_path}")
            return 1
        raw_text = src_path.read_text(encoding="utf-8").strip()
        source_label = f"file ({src_path.name})"
    elif args.edit:
        raw_text = read_via_textedit().strip()
        source_label = "TextEdit"
    else:
        raw_text = read_clipboard().strip()
        source_label = "Mac clipboard"

    if not raw_text:
        print(f"No text found in {source_label}. Copy your entry with Cmd+C first, then run this command again.")
        return 0

    word_count = len(raw_text.split())
    para_count = len([b for b in re.split(r"\n\s*\n", raw_text.replace("\r\n", "\n")) if b.strip()])
    auto_preview = make_auto_preview(raw_text)

    print(f"\n=== New 2026+ Entry ({display_date}) ===")
    print(f"Source:  {source_label}")
    print(f"Length:  {word_count} words, {para_count} paragraph(s)")
    print(f"\nIndex preview line:\n  {auto_preview}")

    try:
        custom_preview = input("\nPress Enter to keep this preview, or type your own 1-2 line preview: ").strip()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. No files were changed.")
        return 0

    preview_text = custom_preview or auto_preview

    print("\n--- Full Entry Preview ---")
    print(raw_text)
    print("--------------------------")

    try:
        choice = input("\nSave and publish to GitHub now? [y/N]: ").strip().lower()
    except (KeyboardInterrupt, EOFError):
        print("\nCancelled. No files were changed.")
        return 0

    if choice not in ("y", "yes"):
        print("Cancelled. No files were changed.")
        return 0

    # Sync with remote first to avoid push conflicts
    pull_res = run_git(["pull", "--rebase", "--autostash"], check=False)
    if pull_res.returncode != 0:
        print("Warning: Could not sync with GitHub before saving:")
        print(pull_res.stderr.strip())
        print("No files were changed. Resolve git sync and try again.")
        return 1

    # Re-read index and generate unique page filename
    content = DIARY_INDEX.read_text(encoding="utf-8")
    slug = make_unique_slug(date_iso)
    entry_file = DOCS_DIR / f"{slug}.html"

    # Write dedicated full-entry page atomically
    entry_html = build_entry_page(display_date, preview_text, raw_text)
    tmp_entry = entry_file.with_suffix(".html.tmp")
    tmp_entry.write_text(entry_html, encoding="utf-8")
    tmp_entry.replace(entry_file)

    # Update docs/2026plus.html index atomically
    index_card = build_index_card(slug, display_date, preview_text)
    updated_index = content.replace(MARKER, f"{MARKER}\n{index_card}\n", 1)
    tmp_index = DIARY_INDEX.with_suffix(".html.tmp")
    tmp_index.write_text(updated_index, encoding="utf-8")
    tmp_index.replace(DIARY_INDEX)

    # Stage ONLY the new entry page and docs/2026plus.html
    run_git([
        "add",
        str(entry_file.relative_to(REPO_DIR)),
        str(DIARY_INDEX.relative_to(REPO_DIR)),
    ])
    commit_msg = f"Add 2026+ entry for {slug}"
    commit_res = run_git(["commit", "-m", commit_msg], check=False)
    if commit_res.returncode != 0:
        print("Commit failed:")
        print(commit_res.stderr.strip() or commit_res.stdout.strip())
        return 1

    push_res = run_git(["push"], check=False)
    if push_res.returncode != 0:
        print("Saved and committed locally, but git push failed:")
        print(push_res.stderr.strip())
        print("Run `git push` manually when ready.")
        return 1

    base_url = get_pages_base_url()
    entry_url = f"{base_url}/{slug}.html" if base_url else f"{slug}.html"
    copied = copy_to_clipboard(entry_url)

    print("\nPublished to GitHub!")
    print(f"Shareable link: {entry_url}")
    if copied:
        print("(Link copied to your clipboard, ready to paste on X or Instagram.)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
