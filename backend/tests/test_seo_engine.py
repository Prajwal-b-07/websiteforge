from pathlib import Path
from app.services.seo_engine import (
    SEOEngine,
    parse_html_for_audit,
    check_title_length,
    check_meta_desc,
    check_h1_count,
    check_heading_skip,
    check_img_alt,
    check_schema_missing,
    check_internal_links,
    check_viewport,
)

FIXTURES_DIR = Path(__file__).parent / "fixtures"
DEFECTIVE_HTML = (FIXTURES_DIR / "defective_page.html").read_text(encoding="utf-8")
CORRECTED_HTML = (FIXTURES_DIR / "corrected_page.html").read_text(encoding="utf-8")


def test_defective_page_fails_all_8_rules():
    engine = SEOEngine()
    result = engine.analyze(DEFECTIVE_HTML, page_slug="defective")

    assert result["score"] == 0.0
    failed_ids = {issue["rule_id"] for issue in result["issues"]}
    assert failed_ids == {
        "TITLE_LENGTH",
        "META_DESC",
        "H1_COUNT",
        "HEADING_SKIP",
        "IMG_ALT",
        "SCHEMA_MISSING",
        "INTERNAL_LINKS",
        "VIEWPORT",
    }


def test_corrected_page_passes_all_8_rules():
    engine = SEOEngine()
    result = engine.run({"html_content": CORRECTED_HTML, "slug": "corrected"})

    assert result["score"] == 100.0
    assert result["issues"] == []


def test_individual_rule_functions():
    bad_audit = parse_html_for_audit(DEFECTIVE_HTML)
    good_audit = parse_html_for_audit(CORRECTED_HTML)

    for fn in (
        check_title_length,
        check_meta_desc,
        check_h1_count,
        check_heading_skip,
        check_img_alt,
        check_schema_missing,
        check_internal_links,
        check_viewport,
    ):
        assert fn(bad_audit, "bad").passed is False, f"{fn.__name__} should fail on defective_page.html"
        assert fn(good_audit, "good").passed is True, f"{fn.__name__} should pass on corrected_page.html"


def test_decorative_image_not_penalized_and_weighted_scoring():
    html = """<!DOCTYPE html>
    <html><head>
      <meta name="viewport" content="width=device-width, initial-scale=1.0">
      <title>Valid Title That Is Over Twenty Characters</title>
      <meta name="description" content="This meta description is well over seventy characters long so it passes the SEO meta description check cleanly.">
      <script type="application/ld+json">{"@context":"https://schema.org","@type":"WebPage"}</script>
    </head><body>
      <h1>Single Heading</h1>
      <a href="/home">Home</a>
      <a href="/contact">Contact</a>
      <img src="/divider.png" role="presentation" alt="">
    </body></html>"""
    result = SEOEngine().analyze(html, "home")
    assert result["score"] == 100.0
    assert result["issues"] == []
