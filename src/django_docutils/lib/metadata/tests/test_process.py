"""Test docutils metadata (docinfo) processing in Django Docutils."""

from __future__ import annotations

import datetime

from django.test import override_settings
from django.utils.encoding import force_bytes
from docutils.core import publish_doctree

from django_docutils.lib.metadata.extract import extract_metadata
from django_docutils.lib.metadata.process import (
    PluginMetadata,
    ProcessedMetadata,
    process_metadata,
)


def test_process_metadata_file() -> None:
    """Assert metadata extracted from reStructuredText docinfo."""
    source = """
===========
Content ok!
===========

:programming_language: javascript
:topic: webpack
:Created: 2017-07-30
:Author: tony

more text

first section
-------------

some content
""".strip()

    doctree = publish_doctree(source=force_bytes(source))

    raw_metadata = extract_metadata(doctree)

    analyzed_metadata = process_metadata(raw_metadata.copy())
    assert set(raw_metadata.keys()) == set(analyzed_metadata.keys())

    assert isinstance(analyzed_metadata["created"], datetime.date)

    assert process_metadata(raw_metadata) != {
        "programming_languages": "javascript",
        "topics": "webpack",
        "created": "2017-07-30",
        "author": "tony",
    }


def test_process_metadata_daytime_timezone() -> None:
    """Verify time of day and timezone (optional) work with dates."""
    source = """
===========
Content ok!
===========

:programming_language: javascript
:topic: webpack
:Created: 2017-07-30 2:30PM
:Author: tony

more text

first section
-------------

some content
""".strip()

    doctree = publish_doctree(source=force_bytes(source))

    raw_metadata = extract_metadata(doctree)

    analyzed_metadata = process_metadata(raw_metadata.copy())
    assert set(raw_metadata.keys()) == set(analyzed_metadata.keys())

    created = analyzed_metadata["created"]

    assert isinstance(created, datetime.datetime)
    assert created.year == 2017
    assert created.month == 7
    assert created.day == 30
    assert created.strftime("%I") == "02"
    assert created.strftime("%p") == "PM"
    assert created.minute == 30


def _replace_metadata(metadata: ProcessedMetadata) -> PluginMetadata:
    """Return the original field names in a new dictionary."""
    return {"fields": tuple(metadata)}


def test_metadata_processor_replacement() -> None:
    """A processor can return a new mutable dictionary containing non-text data."""
    source = {"topic": "docs"}
    with override_settings(DJANGO_DOCUTILS_LIB_RST={"metadata_processors": []}):
        assert process_metadata(source) is source
    with override_settings(
        DJANGO_DOCUTILS_LIB_RST={
            "metadata_processors": [f"{__name__}._replace_metadata"]
        },
    ):
        result = process_metadata(source)
    assert result is not source
    assert result["fields"] == ("topic",)
    result["topic"] = "updated"
    assert source == {"topic": "docs"}
