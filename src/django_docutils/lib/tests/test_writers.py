"""Tests for Django Docutils Writers."""

from __future__ import annotations

import typing as t
from unittest import SkipTest
from unittest.mock import patch

from django.test import override_settings
from django.utils.encoding import force_bytes
from docutils import nodes
from docutils.core import publish_doctree
from docutils.parsers.rst.directives.images import Image
from docutils.writers.html5_polyglot import Writer

from django_docutils.lib.publisher import (
    publish_html_from_doctree,
    publish_parts_from_doctree,
)
from django_docutils.lib.settings import DJANGO_DOCUTILS_LIB_RST
from django_docutils.lib.writers import (
    DjangoDocutilsHTMLTranslator,
    DjangoDocutilsWriter,
)

if t.TYPE_CHECKING:
    import pathlib

    import pytest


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


def test_object_label_with_extra_ids() -> None:
    """Keep every target when the object uses its filename as the label."""
    document = publish_doctree("")
    document += nodes.image(uri="rock&roll.swf", ids=["film", "trailer"])
    # The system MIME database can assign different types to the same extension.
    with patch(
        "mimetypes.guess_type", return_value=("application/x-shockwave-flash", None)
    ):
        html = publish_html_from_doctree(document)

    assert html is not None
    assert 'id="film"' in html
    assert '<span id="trailer"></span>rock&amp;roll.swf</object>' in html


@override_settings(
    DJANGO_DOCUTILS_LIB_RST={
        "allow_unsafe_docutils_settings": True,
        "docutils": {"file_insertion_enabled": True},
    },
)
def test_embedded_video_link(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Link to the embedded video even when a translator formats tags differently."""
    if "loading" not in (Image.option_spec or {}):
        msg = "This Docutils release lacks the per-image loading option"
        raise SkipTest(msg)

    class CustomTranslator(DjangoDocutilsHTMLTranslator):
        def starttag(
            self,
            node: nodes.Element,
            tagname: str,
            suffix: str = "\n",
            empty: bool = False,
            **attributes: object,
        ) -> str:
            tag = super().starttag(node, tagname, suffix, empty, **attributes)
            if tagname == "video":
                return tag.replace('"', "'").replace(" src=", " src = ")
            return tag

    monkeypatch.chdir(tmp_path)
    (tmp_path / "rock&roll.mp4").write_bytes(b"video")
    document = publish_doctree(
        ".. image:: rock&roll.mp4\n   :loading: embed\n\n.. image:: jazz.mp4",
    )
    writer = DjangoDocutilsWriter()
    writer.translator_class = CustomTranslator
    html = publish_parts_from_doctree(document, writer=writer)["fragment"]

    url = "data:video/mp4;base64,dmlkZW8="
    assert f"src = '{url}'" in html
    assert f'<a href="{url}">rock&amp;roll.mp4</a>' in html
    assert '<a href="jazz.mp4">jazz.mp4</a>' in html
