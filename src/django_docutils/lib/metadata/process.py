"""Metadata is a catch-all term for information for an RST document.

It can be pulled from the RST file itself, such as:

- The Title/Subtitle of the document
- The docinfo attributes

In the case of directory-style projects, the manifest.json.

These optional pipeline functions can be configured to to create, read,
update, and delete metadata from RST projects.

To set metadata processors, use DJANGO_DOCUTILS_LIB_RST['metadata_processors']::

    DJANGO_DOCUTILS_LIB_RST = {
        'metadata_processors': [
            'django_docutils.lib.metadata.processors.process_datetime'
        ],
    }

The order of the processors will be respected.

The function accepts one argument, the metadata dictionary, and returns the
same dictionary::

    def process_datetime(metadata):
        # create, read, update, delete metadata from the RST document
        return metadata

See *processors.py* for more examples.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import TypeAlias

from django.utils.module_loading import import_string

from django_docutils.lib.settings import DJANGO_DOCUTILS_LIB_RST

PluginMetadata: TypeAlias = dict[str, object]
ProcessedMetadata: TypeAlias = dict[str, str] | PluginMetadata


def process_metadata(metadata: dict[str, str]) -> ProcessedMetadata:
    """Return objects from RST metadata pulled from document source.

    This will turn things like string dates into time-zone'd dateutil objects.

    Parameters
    ----------
    metadata : dict
        Data returned from processing an RST file

    Returns
    -------
    dict
        The input dictionary when no processors run, otherwise the dictionary
        returned by the last processor. Check value types before use.
    """
    result: ProcessedMetadata = metadata
    for path in DJANGO_DOCUTILS_LIB_RST.get("metadata_processors", []):
        processor: Callable[[ProcessedMetadata], ProcessedMetadata] = import_string(
            path
        )
        result = processor(result)
    return result
