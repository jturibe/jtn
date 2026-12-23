#!/usr/bin/env python3
"""
Create a new weekly issue Markdown file in ./issues/ with the next issue number.
Usage:
  python3 new_issue.py "Your Issue Title"
"""

from __future__ import annotations

import datetime as dt
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ISSUES_DIR = ROOT / "issues"


def slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^a-z0-9]+", "-", text)
    return text.strip("-") or "untitled"


def next_issue_number() -> int:
    highest = 0
    for path in ISSUES_DIR.glob("*.md"):
        m = re.match(r"^(\d+)", path.stem)
        if m:
            highest = max(highest, int(m.group(1)))
    return highest + 1


def main() -> None:
    ISSUES_DIR.mkdir(parents=True, exist_ok=True)
    title = " ".join(sys.argv[1:]).strip() if len(sys.argv) > 1 else "Untitled Issue"
    num = next_issue_number()
    today = dt.date.today().isoformat()
    filename = f"{num:03d}-{slugify(title)}.md"
    target = ISSUES_DIR / filename

    template = f"""---
issue: {num}
title: {title}
subtitle: One-line summary or hook for this week.
date: {today}
location: New York
tags: Notes
---

Start writing here...

:::book
title: Book Title
author: Author Name
url: https://www.goodreads.com/
note: Why this book stood out this week.
:::

:::link
title: Interesting Article or Report
source: Publication
url: https://example.com
note: Short takeaway.
:::
"""

    target.write_text(template, encoding="utf-8")
    print(f"Created {target}")


if __name__ == "__main__":
    main()
