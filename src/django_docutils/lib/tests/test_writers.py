"""Tests for Django Docutils Writers."""

from __future__ import annotations

from django.utils.encoding import force_bytes
from docutils import nodes
from docutils.core import publish_doctree
from docutils.writers.html5_polyglot import Writer

from django_docutils.lib.publisher import (
    publish_html_from_doctree,
    publish_parts_from_doctree,
)
from django_docutils.lib.settings import DJANGO_DOCUTILS_LIB_RST
from django_docutils.lib.writers import DjangoDocutilsWriter


def test_HTMLWriter_hides_docinfo() -> None:
    """Assert HTMLWriter hides docinfo."""
    docutils_settings = dict(DJANGO_DOCUTILS_LIB_RST.get("docutils", {}))

    content = """
===========
Hello world
===========

:key1: value
:key2: value

more text

first section
-------------

some content
""".strip()

    doctree = publish_doctree(
        source=force_bytes(content),
        settings_overrides=docutils_settings,
    )

    # Test that normal writer will show docinfo in HTML
    parts = publish_parts_from_doctree(
        doctree,
        writer=Writer(),
        settings_overrides=docutils_settings,
    )
    assert "key1" in parts["html_body"]

    # Our writer should *not* output docinto
    parts = publish_parts_from_doctree(
        doctree,
        writer=DjangoDocutilsWriter(),
        settings_overrides=docutils_settings,
    )

    assert "key1" not in parts["html_body"]
    assert "first section" in parts["html_body"]


def test_section_heading_links() -> None:
    """Link headings only when their section has an ID."""
    doctree = publish_doctree("")
    doctree += nodes.section("", nodes.title("", "Overview"), ids=["overview"])
    doctree += nodes.section("", nodes.title("", "Notes"))

    html = publish_html_from_doctree(doctree)

    assert html is not None
    assert 'href="#overview">Overview</a>' in html
    assert "<h2>Notes</h2>" in html
