#!/usr/bin/env python3
"""
Safely add a new daily entry to the 2026+ diary and publish it to GitHub Pages.

Usage:
    ./add_entry.py
    ./add_entry.py --date 2027-01-01
"""

import argparse
import datetime
import html
import re
import subprocess
import sys
from pathlib import Path

REPO_DIR = Path(__file__).resolve().parent
DIARY_FILE = REPO_DIR / "docs" / "2026plus.html"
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


def make_unique_anchor(content: str, date_str: str) -> str:
    anchor = date_str
    counter = 2
    while f'id="{anchor}"' in content:
        anchor = f"{date_str}-{counter}"
        counter += 1
    return anchor


def format_paragraphs(raw_text: str) -> str:
    blocks = [b.strip() for b in re.split(r"\n\s*\n", raw_text.strip()) if b.strip()]
    formatted = []
    for block in blocks:
        lines = [html.escape(line.strip()) for line in block.splitlines() if line.strip()]
        joined = "<br>\n        ".join(lines)
        formatted.append(f"      <p>\n        {joined}\n      </p>")
    return "\n".join(formatted)


def build_article(anchor: str, display_date: str, raw_text: str) -> str:
    paragraphs = format_paragraphs(raw_text)
    return (
        f'    <article class="diary-entry" id="{anchor}">\n'
        f'      <div class="entry-date">\n'
        f'        <a href="#{anchor}">{display_date}</a>\n'
        f'      </div>\n'
        f'{paragraphs}\n'
        f'    </article>'
    )


def copy_to_clipboard(text: str) -> bool:
    try:
        subprocess.run(["pbcopy"], input=text, text=True, check=True)
        return True
    except Exception:
        return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Add a new daily entry to 2026+.")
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

    if not DIARY_FILE.exists():
        print(f"Error: Could not find {DIARY_FILE}")
        return 1

    content = DIARY_FILE.read_text(encoding="utf-8")
    if MARKER not in content:
        print(f"Error: Could not find {MARKER} in {DIARY_FILE.name}.")
        return 1

    # Warn if there are unrelated uncommitted changes
    status = run_git(["status", "--porcelain"], check=False).stdout.strip()
    if status:
        print("Note: You currently have uncommitted changes in this repo:")
        print(status)
        print()

    date_iso = entry_date.isoformat()
    display_date = entry_date.strftime("%B %-d, %Y")
    anchor = make_unique_anchor(content, date_iso)

    print(f"=== New 2026+ Entry ({display_date}) ===")
    print("Type or paste your entry below.")
    print("Leave a blank line between paragraphs.")
    print("When finished, press Enter, then press Control+D:\n")

    try:
        raw_text = sys.stdin.read().strip()
    except KeyboardInterrupt:
        print("\nCancelled. No files were changed.")
        return 0

    if not raw_text:
        print("\nEmpty entry. Cancelled—no files were changed.")
        return 0

    print("\n--- Preview ---")
    print(f"Date:   {display_date}")
    print(f"Anchor: #{anchor}")
    print(raw_text)
    print("---------------")

    # Re-open /dev/tty for confirmation since stdin hit EOF on Ctrl+D
    try:
        with open("/dev/tty", "r", encoding="utf-8") as tty:
            sys.stdout.write("\nSave and publish to GitHub now? [y/N]: ")
            sys.stdout.flush()
            choice = tty.readline().strip().lower()
    except OSError:
        choice = "n"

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

    # Re-read in case pull updated the file
    content = DIARY_FILE.read_text(encoding="utf-8")
    anchor = make_unique_anchor(content, date_iso)
    article_html = build_article(anchor, display_date, raw_text)
    updated_content = content.replace(MARKER, f"{MARKER}\n{article_html}\n", 1)

    # Atomic write via temporary file
    tmp_file = DIARY_FILE.with_suffix(".html.tmp")
    tmp_file.write_text(updated_content, encoding="utf-8")
    tmp_file.replace(DIARY_FILE)

    # Stage ONLY docs/2026plus.html so nothing else is accidentally committed
    run_git(["add", str(DIARY_FILE.relative_to(REPO_DIR))])
    commit_msg = f"Add 2026+ entry for {anchor}"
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
    entry_url = f"{base_url}/2026plus.html#{anchor}" if base_url else f"2026plus.html#{anchor}"
    copied = copy_to_clipboard(entry_url)

    print("\nPublished to GitHub!")
    print(f"Shareable link: {entry_url}")
    if copied:
        print("(Link copied to your clipboard—ready to paste on X or Instagram.)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
