from app.services.geo_engine import GEOEngine


GOOD_HTML = """<!DOCTYPE html>
<html>
<head>
  <script type="application/ld+json">
  {"@context": "https://schema.org", "@type": "Organization", "name": "Apex Roofing"}
  </script>
</head>
<body>
  <main>
    <h1>What Roof Repair Services Does Apex Roofing Offer in Austin?</h1>
    <p>Apex Roofing provides emergency roof repair and full roof replacement for homeowners in Austin. Our certified team handles inspections and storm restoration.</p>
    <h2>Why Choose Apex Roofing in Austin</h2>
    <ul>
      <li>Roof Repair</li>
      <li>Roof Replacement</li>
    </ul>
    <h2>How Does Roof Repair Work?</h2>
    <p>According to internal inspection guidelines, we inspect shingles and flashing first.</p>
    <h2>What Is Included in Roof Replacement?</h2>
    <p>We remove old materials and install weatherproof roofing systems.</p>
  </main>
</body>
</html>"""


def test_geo_engine_passes_well_structured_page():
    engine = GEOEngine()
    ctx = {
        "business_name": "Apex Roofing",
        "location": "Austin",
        "services": ["Roof Repair", "Roof Replacement"],
        "primary_question": "What roof repair services does Apex Roofing offer in Austin?",
    }
    res = engine.run({"html_content": GOOD_HTML, "slug": "home", "context": ctx})
    assert res["score"] == 100.0
    assert res["issues"] == []


def test_geo_engine_flags_missing_entity_consistency_faq_source_and_structure():
    poor_html = """<!DOCTYPE html>
    <html>
    <head>
      <script type="application/ld+json">
      {"@context": "https://schema.org", "@type": "Organization", "name": "Wrong Brand Name"}
      </script>
    </head>
    <body>
      <h1>Hi</h1>
      <p>We are the best company since 1998 with 99% satisfaction.</p>
    </body>
    </html>"""
    ctx = {
        "business_name": "Apex Roofing",
        "location": "Austin",
        "services": ["Roof Repair", "Gutter Cleaning"],
        "primary_question": "What roof repair services does Apex Roofing offer?",
    }

    home_res = GEOEngine().analyze(poor_html, page_slug="home", context=ctx)
    home_failed = {i["rule_id"] for i in home_res["issues"]}
    assert "ANSWER_FIRST" in home_failed
    assert "ENTITY_CLARITY" in home_failed
    assert "CONSISTENCY" in home_failed
    assert "SOURCE_CUES" in home_failed
    assert "STRUCTURE" in home_failed

    faq_res = GEOEngine().analyze(poor_html, page_slug="faq", context=ctx)
    faq_failed = {i["rule_id"] for i in faq_res["issues"]}
    assert "FAQ_COVERAGE" in faq_failed

    # Verify AI-assisted rules are explicitly labeled as suggestions
    for issue in home_res["issues"]:
        if issue["rule_id"] in ("ANSWER_FIRST", "SOURCE_CUES"):
            assert issue["ai_assisted"] is True
            assert "AI-assisted" in issue["description"]
