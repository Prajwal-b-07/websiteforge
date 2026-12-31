import io
import uuid
import zipfile
from app.models.project import Project, ProjectStatus
from app.models.page import Page
from app.services.export_service import ExportService


def test_export_service_creates_valid_zip():
    project = Project(
        id=uuid.uuid4(),
        owner_id=uuid.uuid4(),
        name="Test Site",
        status=ProjectStatus.active,
    )
    pages = [
        Page(
            id=uuid.uuid4(),
            project_id=project.id,
            slug="home",
            title="Home | Test Site",
            html_content='<html><body><nav><a href="/home">Home</a><a href="/about">About</a></nav><h1>Home</h1></body></html>',
            css_content="body { font-family: sans-serif; }",
        ),
        Page(
            id=uuid.uuid4(),
            project_id=project.id,
            slug="about",
            title="About | Test Site",
            html_content='<html><body><a href="/home">Back</a><h1>About</h1></body></html>',
            css_content="",
        ),
    ]

    zip_bytes = ExportService().export(project, pages)
    assert len(zip_bytes) > 0

    with zipfile.ZipFile(io.BytesIO(zip_bytes), "r") as zf:
        names = set(zf.namelist())
        assert {"home.html", "about.html", "index.html", "style.css", "README.txt"}.issubset(names)
        home_html = zf.read("home.html").decode("utf-8")
        assert "<h1>Home</h1>" in home_html
        assert 'href="about.html"' in home_html
        assert 'href="/about"' not in home_html
        assert "home.html" in zf.read("index.html").decode("utf-8")
