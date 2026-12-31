import io
import re
import zipfile
from app.models.project import Project
from app.models.page import Page


class ExportService:
    """Creates a downloadable ZIP archive of all project pages."""

    def _rewrite_offline_links(self, html: str, slugs: set[str]) -> str:
        """Rewrite root-relative internal page links (e.g. href="/about") to relative .html files."""
        def _replace(match: re.Match) -> str:
            quote = match.group(1)
            slug = match.group(2)
            suffix = match.group(3) or ""
            if slug in slugs:
                return f"href={quote}{slug}.html{suffix}{quote}"
            return match.group(0)

        slug_pattern = "|".join(re.escape(s) for s in sorted(slugs, key=len, reverse=True))
        if slug_pattern:
            html = re.sub(
                rf'href=(["\'])/({slug_pattern})(#[^"\']*)?\1',
                _replace,
                html,
            )
        html = re.sub(r'href=(["\'])/\1', r'href=\1index.html\1', html)
        return html

    def export(self, project: Project, pages: list[Page]) -> bytes:
        """
        Build a ZIP with one HTML file per page, plus a shared style.css.
        Returns the raw ZIP bytes.
        """
        buffer = io.BytesIO()
        slugs = {p.slug for p in pages if p.slug}

        with zipfile.ZipFile(buffer, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            # Collect shared CSS (use first page's css_content as base)
            shared_css = ""
            for page in pages:
                if page.css_content:
                    shared_css = page.css_content
                    break

            if shared_css:
                zf.writestr("style.css", shared_css)

            # Write each page as an HTML file with offline relative links and shared CSS link
            for page in pages:
                html = page.html_content or self._stub_html(page, project)
                html = re.sub(
                    r'<link\b[^>]*rel=["\']stylesheet["\'][^>]*href=["\'](?:/?css/)?(?:styles?|design-system)\.css["\'][^>]*>\s*',
                    "",
                    html,
                    flags=re.IGNORECASE,
                )
                if shared_css and 'href="style.css"' not in html and "</head>" in html:
                    html = html.replace("</head>", '  <link rel="stylesheet" href="style.css">\n</head>', 1)
                html = self._rewrite_offline_links(html, slugs)
                filename = f"{page.slug}.html"
                zf.writestr(filename, html)

            # Write a simple index.html redirect to home
            index_html = self._index_html(project, pages)
            zf.writestr("index.html", index_html)

            # Write sitemap.xml, robots.txt, and 404.html for SEO compliance
            zf.writestr("sitemap.xml", self._sitemap_xml(project, pages))
            zf.writestr("robots.txt", self._robots_txt(project))
            zf.writestr("404.html", self._not_found_html(project))

            # Write README
            zf.writestr("README.txt", self._readme(project, pages))

        buffer.seek(0)
        return buffer.read()

    def _stub_html(self, page: Page, project: Project) -> str:
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{page.meta_title or page.title}</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<h1>{page.title}</h1>
<p>Content for {project.name} – {page.slug} page.</p>
<nav>
  <a href="index.html">Home</a>
</nav>
</body>
</html>"""

    def _index_html(self, project: Project, pages: list[Page]) -> str:
        home = next((p for p in pages if p.slug == "home"), None)
        if home:
            target = "home.html"
        else:
            target = f"{pages[0].slug}.html" if pages else "home.html"
        return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="UTF-8">
<meta http-equiv="refresh" content="0; url={target}">
<title>{project.name}</title>
</head>
<body>
<p>Redirecting to <a href="{target}">{project.name}</a>…</p>
</body>
</html>"""

    def _sitemap_xml(self, project: Project, pages: list[Page], base_url: str = "") -> str:
        prefix = base_url.rstrip("/") if base_url else ""
        urls = "\n".join(
            f"  <url><loc>{prefix}/{'home.html' if p.slug == 'home' else p.slug + '.html'}</loc></url>"
            for p in pages
        )
        return (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            f"{urls}\n"
            "</urlset>\n"
        )

    def _robots_txt(self, project: Project, base_url: str = "") -> str:
        sitemap_ref = f"{base_url.rstrip('/')}/sitemap.xml" if base_url else "/sitemap.xml"
        return (
            "User-agent: *\n"
            "Allow: /\n"
            f"Sitemap: {sitemap_ref}\n"
        )

    def _not_found_html(self, project: Project) -> str:
        return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<meta name="robots" content="noindex, follow">
<title>Page Not Found | {project.name}</title>
<link rel="stylesheet" href="style.css">
</head>
<body>
<main class="container" style="padding:4rem 0;text-align:center;">
  <h1>404 — Page Not Found</h1>
  <p>The page you requested on {project.name} could not be found.</p>
  <a href="index.html" class="btn btn-primary">Return Home</a>
</main>
</body>
</html>"""

    def _readme(self, project: Project, pages: list[Page]) -> str:
        page_list = "\n".join(f"  - {p.slug}.html  ({p.title})" for p in pages)
        return f"""WebsiteForge Export
====================
Project : {project.name}
Status  : {project.status.value if project.status else 'draft'}

Pages included:
{page_list}

To view locally:
  Open index.html in your browser.

Generated by WebsiteForge.
"""
