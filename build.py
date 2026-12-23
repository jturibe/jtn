#!/usr/bin/env python3
"""
jtn — Minimal zero-dependency static site generator.
Reads Markdown files from ./issues/ and outputs a static site to ./dist/.

Supported custom blocks inside Markdown:

:::book
title: The Power Broker
author: Robert A. Caro
url: https://www.goodreads.com/book/show/1111.The_Power_Broker
note: Optional short note about why you're linking it.
:::

:::link
title: Article or Report Title
source: Financial Times
url: https://example.com
note: Optional short note.
:::
"""

from __future__ import annotations

import datetime as dt
import html
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ISSUES_DIR = ROOT / "issues"
STATIC_DIR = ROOT / "static"
DIST_DIR = ROOT / "dist"


def parse_frontmatter(raw: str) -> tuple[dict[str, str], str]:
    """Parse simple YAML-style key: value frontmatter delimited by ---."""
    raw = raw.lstrip("\ufeff")
    if not raw.startswith("---"):
        return {}, raw

    parts = raw.split("---", 2)
    if len(parts) < 3:
        return {}, raw

    meta: dict[str, str] = {}
    for line in parts[1].splitlines():
        line = line.strip()
        if not line or line.startswith("#") or ":" not in line:
            continue
        key, val = line.split(":", 1)
        meta[key.strip().lower()] = val.strip().strip('"').strip("'")

    return meta, parts[2].lstrip("\n")


def format_date(date_str: str) -> str:
    """Format YYYY-MM-DD as 'DEC 23, 2026'."""
    try:
        parsed = dt.date.fromisoformat(date_str)
        return parsed.strftime("%b %d, %Y").upper()
    except ValueError:
        return date_str.upper()


def parse_inline(text: str) -> str:
    """Convert inline Markdown (links, bold, italic, code) to HTML."""
    # Escape HTML first
    text = html.escape(text, quote=False)

    # Inline code `...`
    code_tokens: list[str] = []

    def _store_code(match: re.Match[str]) -> str:
        code_tokens.append(f"<code>{match.group(1)}</code>")
        return f"\x00CODE{len(code_tokens) - 1}\x00"

    text = re.sub(r"`([^`]+)`", _store_code, text)

    # Links [label](url)
    def _render_link(match: re.Match[str]) -> str:
        label = match.group(1)
        url = html.escape(match.group(2).strip(), quote=True)
        external = url.startswith(("http://", "https://"))
        attrs = ' target="_blank" rel="noopener noreferrer"' if external else ""
        return f'<a href="{url}"{attrs}>{label}</a>'

    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", _render_link, text)

    # Bold **...**
    text = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", text)

    # Italic *...* or _..._
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<em>\1</em>", text)
    text = re.sub(r"(?<!\w)_([^_]+)_(?!\w)", r"<em>\1</em>", text)

    # Restore code tokens
    for idx, token in enumerate(code_tokens):
        text = text.replace(f"\x00CODE{idx}\x00", token)

    return text


def render_ref_card(kind: str, block_lines: list[str]) -> str:
    """Render a :::book or :::link custom block as a brutalist card."""
    data: dict[str, str] = {}
    for line in block_lines:
        if ":" in line:
            k, v = line.split(":", 1)
            data[k.strip().lower()] = v.strip()

    title = html.escape(data.get("title", "Untitled"))
    url = html.escape(data.get("url", "#"), quote=True)
    note = html.escape(data.get("note", ""))

    if kind == "book":
        badge_cls = "ref-badge ref-badge--book"
        badge_label = "BOOK"
        source = html.escape(data.get("author", ""))
    else:
        badge_cls = "ref-badge ref-badge--link"
        badge_label = html.escape(data.get("type", "LINK").upper())
        source = html.escape(data.get("source", ""))

    source_html = f'<span class="ref-source">{source}</span>' if source else ""
    note_html = f'<p class="ref-note">{note}</p>' if note else ""

    return (
        f'<a class="ref-card" href="{url}" target="_blank" rel="noopener noreferrer">\n'
        f'  <div class="ref-card-top">\n'
        f'    <div class="ref-card-meta">\n'
        f'      <span class="{badge_cls}">{badge_label}</span>\n'
        f'      {source_html}\n'
        f'    </div>\n'
        f'    <span class="ref-arrow" aria-hidden="true">↗</span>\n'
        f'  </div>\n'
        f'  <h4 class="ref-title">{title}</h4>\n'
        f'  {note_html}\n'
        f'</a>'
    )


def markdown_to_html(md: str) -> str:
    """Convert Markdown with :::book / :::link blocks to clean HTML."""
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i]
        stripped = line.strip()

        # Blank line
        if not stripped:
            i += 1
            continue

        # Custom card blocks: :::book or :::link
        if stripped in (":::book", ":::link"):
            kind = stripped[3:]
            i += 1
            block_lines: list[str] = []
            while i < n and lines[i].strip() != ":::":
                block_lines.append(lines[i])
                i += 1
            i += 1  # consume closing :::
            out.append(render_ref_card(kind, block_lines))
            continue

        # Horizontal rule
        if stripped in ("---", "***", "___"):
            out.append("<hr>")
            i += 1
            continue

        # Headings
        heading_match = re.match(r"^(#{1,3})\s+(.+)$", stripped)
        if heading_match:
            level = len(heading_match.group(1))
            tag = f"h{min(level + 1, 4)}" if level == 1 else f"h{level}"
            out.append(f"<{tag}>{parse_inline(heading_match.group(2))}</{tag}>")
            i += 1
            continue

        # Blockquote
        if stripped.startswith(">"):
            quote_lines: list[str] = []
            while i < n and lines[i].strip().startswith(">"):
                quote_lines.append(lines[i].strip().lstrip(">").strip())
                i += 1
            quote_html = "<p>" + "<br>".join(parse_inline(q) for q in quote_lines) + "</p>"
            out.append(f"<blockquote>{quote_html}</blockquote>")
            continue

        # Unordered list
        if re.match(r"^[-*]\s+", stripped):
            items: list[str] = []
            while i < n and re.match(r"^[-*]\s+", lines[i].strip()):
                item_text = re.sub(r"^[-*]\s+", "", lines[i].strip())
                items.append(f"<li>{parse_inline(item_text)}</li>")
                i += 1
            out.append("<ul>\n" + "\n".join(items) + "\n</ul>")
            continue

        # Ordered list
        if re.match(r"^\d+\.\s+", stripped):
            items = []
            while i < n and re.match(r"^\d+\.\s+", lines[i].strip()):
                item_text = re.sub(r"^\d+\.\s+", "", lines[i].strip())
                items.append(f"<li>{parse_inline(item_text)}</li>")
                i += 1
            out.append("<ol>\n" + "\n".join(items) + "\n</ol>")
            continue

        # Paragraph
        para_lines: list[str] = []
        while i < n:
            cur = lines[i].strip()
            if (
                not cur
                or cur in (":::book", ":::link", "---", "***", "___")
                or cur.startswith(("#", ">"))
                or re.match(r"^([-*]|\d+\.)\s+", cur)
            ):
                break
            para_lines.append(cur)
            i += 1
        out.append(f"<p>{parse_inline(' '.join(para_lines))}</p>")

    return "\n\n".join(out)


def render_shell(
    *,
    page_title: str,
    body_html: str,
    asset_prefix: str,
    active_nav: str,
) -> str:
    """Wrap page content in the brutalist jtn layout shell."""
    home_href = f"{asset_prefix}index.html" if asset_prefix else "./"
    archive_href = f"{asset_prefix}archive/index.html"
    css_href = f"{asset_prefix}static/style.css"

    latest_cls = "nav-link is-active" if active_nav == "latest" else "nav-link"
    archive_cls = "nav-link is-active" if active_nav == "archive" else "nav-link"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <meta name="robots" content="noindex, nofollow">
  <title>{html.escape(page_title)}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com">
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
  <link href="https://fonts.googleapis.com/css2?family=DM+Sans:ital,opsz,wght@0,9..40,400..700;1,9..40,400..600&family=JetBrains+Mono:wght@400;500;600;700;800&family=Space+Grotesk:wght@500;600;700&display=swap" rel="stylesheet">
  <link rel="stylesheet" href="{css_href}">
</head>
<body>
  <header class="site-header">
    <div class="header-inner">
      <a class="logo-link" href="{home_href}" aria-label="jtn — Latest Issue">
        <span class="logo-mark">jtn</span>
      </a>
      <nav class="site-nav" aria-label="Primary">
        <a class="{latest_cls}" href="{home_href}">Latest</a>
        <a class="{archive_cls}" href="{archive_href}">Archive</a>
      </nav>
    </div>
  </header>

  <main>
    {body_html}
  </main>
</body>
</html>
"""


def render_issue_article(
    issue: dict,
    prev_issue: dict | None,
    next_issue: dict | None,
    asset_prefix: str,
) -> str:
    """Render a single issue centered on the page."""
    tags_html = "".join(
        f'<span class="tag">{html.escape(t)}</span>' for t in issue["tags"]
    )
    location_html = (
        f'<span class="meta-sep">/</span><span>{html.escape(issue["location"])}</span>'
        if issue["location"]
        else ""
    )
    subtitle_html = (
        f'<p class="issue-subtitle">{html.escape(issue["subtitle"])}</p>'
        if issue["subtitle"]
        else ""
    )

    nav_parts: list[str] = []
    if prev_issue:
        prev_href = f"{asset_prefix}issues/{prev_issue['slug']}/index.html"
        nav_parts.append(
            f'<a class="issue-nav-btn" href="{prev_href}">'
            f'<span class="issue-nav-label">← Previous · #{prev_issue["num_str"]}</span>'
            f'<span class="issue-nav-title">{html.escape(prev_issue["title"])}</span>'
            f"</a>"
        )
    if next_issue:
        next_href = f"{asset_prefix}issues/{next_issue['slug']}/index.html"
        nav_parts.append(
            f'<a class="issue-nav-btn issue-nav-btn--right" href="{next_href}">'
            f'<span class="issue-nav-label">Next · #{next_issue["num_str"]} →</span>'
            f'<span class="issue-nav-title">{html.escape(next_issue["title"])}</span>'
            f"</a>"
        )
    else:
        archive_href = f"{asset_prefix}archive/index.html"
        nav_parts.append(
            f'<a class="issue-nav-btn issue-nav-btn--right" href="{archive_href}">'
            f'<span class="issue-nav-label">Browse all</span>'
            f'<span class="issue-nav-title">Open Archive →</span>'
            f"</a>"
        )

    return f"""<article class="issue-container">
      <div class="issue-meta-bar">
        <div class="issue-meta-left">
          <span class="issue-number">ISSUE #{issue["num_str"]}</span>
          <span>{html.escape(issue["date_display"])}</span>
          {location_html}
        </div>
        <div class="issue-tags">{tags_html}</div>
      </div>

      <h1 class="issue-title">{html.escape(issue["title"])}</h1>
      {subtitle_html}

      <div class="issue-body">
        {issue["body_html"]}
      </div>

      <nav class="issue-footer-nav" aria-label="Issue navigation">
        {"".join(nav_parts)}
      </nav>
    </article>"""


def render_archive(issues: list[dict]) -> str:
    """Render the archive with a left title index and right vertical stack of issue cards."""
    all_tags: list[str] = sorted({t for issue in issues for t in issue["tags"]})
    filter_buttons = ['<button class="filter-btn is-active" data-filter="all">All</button>']
    for tag in all_tags:
        t_esc = html.escape(tag)
        filter_buttons.append(
            f'<button class="filter-btn" data-filter="{t_esc.lower()}">{t_esc}</button>'
        )

    index_items: list[str] = []
    cards: list[str] = []
    for issue in issues:
        href = f"../issues/{issue['slug']}/index.html"
        anchor_id = f"issue-{issue['num_str']}"
        tags_attr = ",".join(t.lower() for t in issue["tags"])
        tags_html = "".join(
            f'<span class="tag">{html.escape(t)}</span>' for t in issue["tags"]
        )
        excerpt = issue["subtitle"] or issue["excerpt"]

        index_items.append(
            f"""<li class="archive-index-item" data-tags="{html.escape(tags_attr)}">
              <a class="archive-index-link" href="#{anchor_id}">
                <span class="archive-index-num">#{issue["num_str"]}</span>
                <span class="archive-index-title">{html.escape(issue["title"])}</span>
              </a>
            </li>"""
        )

        cards.append(
            f"""<a id="{anchor_id}" class="issue-card" href="{href}" data-tags="{html.escape(tags_attr)}">
          <div>
            <div class="issue-card-top">
              <span class="issue-card-num">#{issue["num_str"]}</span>
              <span class="issue-card-date">{html.escape(issue["date_display"])}</span>
            </div>
            <h2 class="issue-card-title">{html.escape(issue["title"])}</h2>
            <p class="issue-card-excerpt">{html.escape(excerpt)}</p>
          </div>
          <div class="issue-card-bottom">
            <div class="issue-tags">{tags_html}</div>
            <span class="issue-card-read">Read →</span>
          </div>
        </a>"""
        )

    count_label = f"{len(issues):02d} {'ISSUE' if len(issues) == 1 else 'ISSUES'}"

    return f"""<section class="archive-container">
      <div class="archive-header">
        <h1 class="archive-title">Archive</h1>
        <span class="archive-count">{count_label}</span>
      </div>

      <div class="filter-bar" role="group" aria-label="Filter issues by topic">
        {"".join(filter_buttons)}
      </div>

      <div class="archive-layout">
        <aside class="archive-sidebar" aria-label="Issue index">
          <ol class="archive-index-list">
            {"".join(index_items)}
          </ol>
        </aside>

        <div class="archive-stack">
          {"".join(cards)}
        </div>
      </div>
    </section>

    <script>
      (function () {{
        const buttons = document.querySelectorAll('.filter-btn');
        const cards = document.querySelectorAll('.issue-card');
        const indexItems = document.querySelectorAll('.archive-index-item');
        buttons.forEach((btn) => {{
          btn.addEventListener('click', () => {{
            const filter = btn.dataset.filter;
            buttons.forEach((b) => b.classList.remove('is-active'));
            btn.classList.add('is-active');
            const toggle = (el) => {{
              const tags = (el.dataset.tags || '').split(',');
              const match = filter === 'all' || tags.includes(filter);
              el.classList.toggle('is-hidden', !match);
            }};
            cards.forEach(toggle);
            indexItems.forEach(toggle);
          }});
        }});
      }})();
    </script>"""


def load_issues(include_drafts: bool = False) -> list[dict]:
    """Load and parse all Markdown files from ./issues/."""
    issues: list[dict] = []
    for path in sorted(ISSUES_DIR.glob("*.md")):
        raw = path.read_text(encoding="utf-8")
        meta, body = parse_frontmatter(raw)

        is_draft = meta.get("draft", "").lower() in ("true", "yes", "1")
        if is_draft and not include_drafts:
            continue

        num = int(meta.get("issue", "0") or 0)
        num_str = f"{num:03d}"
        slug = path.stem
        tags = [t.strip() for t in meta.get("tags", "").split(",") if t.strip()]

        # Fallback excerpt from first plain paragraph
        first_para = ""
        for line in body.splitlines():
            s = line.strip()
            if s and not s.startswith(("#", ">", ":::", "-", "*")):
                first_para = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", s)
                first_para = re.sub(r"[*_`]", "", first_para)
                break

        issues.append(
            {
                "num": num,
                "num_str": num_str,
                "slug": slug,
                "title": meta.get("title", slug),
                "subtitle": meta.get("subtitle", ""),
                "date": meta.get("date", ""),
                "date_display": format_date(meta.get("date", "")),
                "location": meta.get("location", ""),
                "tags": tags,
                "excerpt": first_para[:160] + ("…" if len(first_para) > 160 else ""),
                "body_html": markdown_to_html(body),
            }
        )

    # Newest first (highest issue number, then date)
    issues.sort(key=lambda x: (x["num"], x["date"]), reverse=True)
    return issues


def build(include_drafts: bool = False) -> None:
    if DIST_DIR.exists():
        shutil.rmtree(DIST_DIR)
    DIST_DIR.mkdir(parents=True, exist_ok=True)

    # Copy static assets
    shutil.copytree(STATIC_DIR, DIST_DIR / "static")

    # Block search engine crawlers by default
    (DIST_DIR / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")

    issues = load_issues(include_drafts=include_drafts)
    if not issues:
        print("No published issues found in ./issues/")
        return

    # 1. Build Home (shows the latest issue centered)
    latest = issues[0]
    prev_of_latest = issues[1] if len(issues) > 1 else None
    home_body = render_issue_article(latest, prev_of_latest, None, asset_prefix="")
    home_html = render_shell(
        page_title=f"jtn — #{latest['num_str']} {latest['title']}",
        body_html=home_body,
        asset_prefix="",
        active_nav="latest",
    )
    (DIST_DIR / "index.html").write_text(home_html, encoding="utf-8")

    # 2. Build Archive
    archive_dir = DIST_DIR / "archive"
    archive_dir.mkdir(parents=True, exist_ok=True)
    archive_body = render_archive(issues)
    archive_html = render_shell(
        page_title="jtn — Archive",
        body_html=archive_body,
        asset_prefix="../",
        active_nav="archive",
    )
    (archive_dir / "index.html").write_text(archive_html, encoding="utf-8")

    # 3. Build individual issue pages
    for idx, issue in enumerate(issues):
        next_issue = issues[idx - 1] if idx > 0 else None
        prev_issue = issues[idx + 1] if idx + 1 < len(issues) else None
        issue_dir = DIST_DIR / "issues" / issue["slug"]
        issue_dir.mkdir(parents=True, exist_ok=True)
        issue_body = render_issue_article(
            issue, prev_issue, next_issue, asset_prefix="../../"
        )
        issue_html = render_shell(
            page_title=f"jtn — #{issue['num_str']} {issue['title']}",
            body_html=issue_body,
            asset_prefix="../../",
            active_nav="",
        )
        (issue_dir / "index.html").write_text(issue_html, encoding="utf-8")

    print(f"Built {len(issues)} issues into {DIST_DIR}/")


if __name__ == "__main__":
    build(include_drafts="--drafts" in sys.argv)
