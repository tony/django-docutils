"""Tests for DocutilsView template view."""

from __future__ import annotations

import typing as t

from docutils.writers import html4css1

from django_docutils.template import DocutilsTemplate, DocutilsTemplates
from django_docutils.views import DocutilsResponse, DocutilsView

from .constants import DEFAULT_RST

if t.TYPE_CHECKING:
    import pathlib

    from django.test import RequestFactory


def test_view(settings: t.Any, tmp_path: pathlib.Path, rf: RequestFactory) -> None:
    """Assert DocutilsView renders HTML from reStructuredText."""
    request = rf.get("/")
    template_dir = tmp_path / "templates"
    if not template_dir.exists():
        template_dir.mkdir()
    settings.TEMPLATES[0].setdefault("DIRS", [str(template_dir)])
    settings.TEMPLATES.append(
        {
            "NAME": "docutils",
            "BACKEND": "django_docutils.template.DocutilsTemplates",
            "DIRS": [str(template_dir)],
            "APP_DIRS": True,
        },
    )
    base_html = template_dir / "base.html"
    base_html.write_text("{{content}}", encoding="utf-8")

    home_rst = template_dir / "home.rst"
    home_rst.write_text(
        DEFAULT_RST,
        encoding="utf-8",
    )

    class HomeView(DocutilsView):
        template_name = "base.html"
        rst_name = "home.rst"

    home_view = HomeView()
    home_view.setup(request)
    rendered_response = home_view.render_to_response()
    assert isinstance(rendered_response, DocutilsResponse)
    rendered_response.render()
    assert (
        rendered_response.content.decode("utf-8")
        == r"""<div class="document" id="hey">
<h1 class="title">hey</h1>
<h2 class="subtitle" id="hi">hi</h2>
<ol class="upperalpha simple">
<li>hows</li>
<li>it</li>
<li>going</li>
<li>today</li>
</ol>
<p><strong>hi</strong>
<em>hi</em></p>
</div>

"""
    )


def test_inline_object_label() -> None:
    """Keep inline spacing and encode only the label in the template's writer."""
    source = """\
Before |logo| after.

.. |logo| image:: rock&roll.svg
   :alt: Rock & Roll
"""
    stock_visit = html4css1.HTMLTranslator.visit_image
    html = DocutilsTemplate(source, {}).render()

    assert 'Before <object data="rock&amp;roll.svg"' in html
    assert ">Rock &amp; Roll</object> after." in html
    assert html4css1.Writer().translator_class is html4css1.HTMLTranslator
    assert html4css1.HTMLTranslator.visit_image is stock_visit


def test_render_does_not_mutate_shared_options(rf: RequestFactory) -> None:
    """Rendering with a request must not leak state into shared options."""
    engine = DocutilsTemplates(
        {
            "NAME": "docutils",
            "DIRS": [],
            "APP_DIRS": False,
            "OPTIONS": {},
        },
    )
    template = engine.from_string("Hello **world**")
    options_before = dict(engine.options)

    html = template.render(request=rf.get("/"))

    assert "world" in html
    assert engine.options == options_before
