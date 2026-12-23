# jtn

Minimal brutalist weekly notes & reading log.

## Weekly workflow (Terminal)

1. **Start a new issue:**
   ```bash
   ./jtn new "Title of this week's issue"
   ```
   Opens/creates the next numbered Markdown file in `issues/`. Add `draft: true` in the top metadata if you don't want it published yet.

2. **Preview locally (includes drafts):**
   ```bash
   ./jtn preview
   ```

3. **Publish online:**
   ```bash
   ./jtn publish
   ```
   Commits and pushes to GitHub. GitHub Actions automatically builds and deploys the site to GitHub Pages in ~30 seconds.

> **No laptop nearby?** You can also create or edit a `.md` file directly inside `issues/` on GitHub.com (even from your phone) — committing it triggers the exact same automatic deploy.

## Embedding Books & Links

Drop these blocks anywhere inside an issue's Markdown:

```markdown
:::book
title: The Power Broker
author: Robert A. Caro
url: https://www.goodreads.com/book/show/1111.The_Power_Broker
note: Optional short takeaway.
:::

:::link
title: Article or Report Title
source: Financial Times
type: Report
url: https://example.com
note: Optional short takeaway.
:::
```
