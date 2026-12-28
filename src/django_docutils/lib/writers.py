"""Docutils writers for Django Docutils, designed for cleaner output."""

from __future__ import annotations

import typing as t
from contextlib import ExitStack

import docutils
from django.conf import settings
from django.utils.module_loading import import_string
from docutils import nodes
from docutils.transforms import Transform
from docutils.writers import html4css1
from docutils.writers.html5_polyglot import HTMLTranslator, Writer

from .sanitize import _sanitize_doctree
from .settings import DJANGO_DOCUTILS_LIB_RST

_NEEDS_OBJECT_ENCODING = docutils.__version_info__ < (0, 23, 1)


class ParentNodeClassTuple(t.NamedTuple):
    """Typing for parent node accepting custom arguments.

    Attributes
    ----------
    parent_node_type : type[docutils.nodes.Node | docutils.nodes.Body]
        Parent node class the title must be wrapped in for this entry to apply.
    args : list[str]
        Positional arguments passed to ``starttag``.
    kwargs : dict[str, str]
        HTML attributes passed to ``starttag``.
    close_tag : str | None
        Closing tag emitted after the title, or ``None`` to keep the default.
    """

    parent_node_type: type[nodes.Node | nodes.Body]
    args: list[str]
    kwargs: dict[str, str]
    close_tag: str | None


def _encode_object_label(
    translator: html4css1.HTMLTranslator | HTMLTranslator,
    node: nodes.image,
    index: int,
) -> None:
    """Keep any extra ID spans Docutils places before the fallback text."""
    label = node.get("alt", node["uri"])
    opening, match, suffix = translator.body[index].rpartition(f"{label}</object>")
    if match:
        translator.body[index] = f"{opening}{translator.encode(label)}</object>{suffix}"


class _TemplateHTMLTranslator(html4css1.HTMLTranslator):
    """Encode object labels in the template backend's HTML4 output."""

    def visit_image(self, node: nodes.image) -> None:
        """Preserve the element and inline spacing Docutils chose."""
        super().visit_image(node)
        if self.body[-1].startswith("<object "):
            _encode_object_label(self, node, -1)


def _configure_html4_writer(writer: html4css1.Writer) -> None:
    """Keep custom translators and use native label encoding when available."""
    if _NEEDS_OBJECT_ENCODING and writer.translator_class is html4css1.HTMLTranslator:
        writer.translator_class = _TemplateHTMLTranslator


class DjangoDocutilsHTMLTranslator(HTMLTranslator):
    """Django Docutils touchups to docutil's HTML renderer."""

    if docutils.__version_info__ < (0, 23, 2):
        _video_src: str | None = None

        def starttag(
            self,
            node: nodes.Element,
            tagname: str,
            suffix: str = "\n",
            empty: bool = False,
            **attributes: object,
        ) -> str:
            """Capture the player's URL before Docutils formats the attributes."""
            if tagname == "video":
                src = attributes.get("src")
                if isinstance(src, str):
                    self._video_src = src
            return super().starttag(node, tagname, suffix, empty, **attributes)

        def visit_image(self, node: nodes.image) -> None:
            """Link to the player's URL and default the label to the original URI."""
            # Docutils appends the element before any messages about it.
            index = len(self.body)
            previous_src, self._video_src = self._video_src, None
            try:
                super().visit_image(node)
                src = self._video_src
            finally:
                self._video_src = previous_src

            element = self.body[index]
            if _NEEDS_OBJECT_ENCODING and element.startswith("<object "):
                _encode_object_label(self, node, index)
                return
            if src is None and not element.startswith("<video "):
                return

            # Keep the player markup and inline spacing Docutils chose.
            player, start, _ = element.partition("<a ")
            _, end, closing = element.rpartition("</a>")
            if not start or not end:
                return

            # A custom translator can supply its own start tag.
            href = self.attval(src if src is not None else node["uri"])
            label = self.encode(node.get("alt", node["uri"]))
            self.body[index] = f'{player}<a href="{href}">{label}</a>{closing}'

    def visit_table(self, node: nodes.table) -> None:
        """Open table."""
        node["classes"].extend(["table"])
        HTMLTranslator.visit_table(self, node)

    def visit_reference(self, node: nodes.Element) -> None:
        """Open reference.

        Changes:

        - Monkeypatch bugfix https://sourceforge.net/p/docutils/bugs/322/
        - Add target _blank to offsite urls
        - Add class offsite for offsite urls
        - Add class insite for insite urls (note, internal is already used
          for reference links in the *same* document)
        """
        atts = {"class": "reference"}

        if "refuri" in node:
            atts["href"] = node["refuri"]
            if self.settings.cloak_email_addresses and atts["href"].startswith(
                "mailto:",
            ):
                atts["href"] = self.cloak_mailto(atts["href"])
                self.in_mailto = True
            atts["class"] += " external"
            if (
                not any(node["refuri"] in host for host in settings.ALLOWED_HOSTS)
                and not node["refuri"].startswith("#")
                and not node["refuri"].startswith("/")
            ):
                atts["target"] = "_blank"
                atts["class"] += " offsite"
                # sphinx sites, a ref wrapping a nodes.literal is a code link
                if isinstance(node[0], nodes.literal):
                    atts["class"] += " code"
            else:
                atts["class"] += " insite"
        else:
            assert "refid" in node, (
                'References must have "refuri" or "refid" attribute.'
            )
            atts["href"] = "#" + node["refid"]
            atts["class"] += " internal"

        try:
            icon = import_string("django_docutils.favicon.rst.nodes.icon")

            if isinstance(node[0], icon):
                atts["class"] = ""
        except ImportError:
            pass
        self.body.append(self.starttag(node, "a", "", empty=False, **atts))

    def visit_title(self, node: nodes.Element) -> None:
        """Visit docutils title.

        Changes:

        - Add backlinks for Contents refid headers

          They're baked inside the Section (parent) of the anchor
          since we're using an ad-hoc contents transformation process
          that builds toc separately from the main content (see templatetags)

        - s/with-subtitle/subtitle for bulma css

        """
        close_tag: str | None = "</p>\n"

        # Link headings to their own section instead of the table of contents.
        if isinstance(node.parent, nodes.section) and node.parent["ids"]:
            node["refid"] = node.parent["ids"][0]

        # specific cases we don't use h{1-6} tags for
        parent_node_classes: list[ParentNodeClassTuple] = [
            ParentNodeClassTuple(
                nodes.topic,
                ["p", ""],
                {"CLASS": "topic-title first"},
                None,
            ),
            ParentNodeClassTuple(
                nodes.sidebar,
                ["p", ""],
                {"CLASS": "sidebar-title"},
                None,
            ),
            ParentNodeClassTuple(
                nodes.Admonition,
                ["p", ""],
                {"CLASS": "admonition-title"},
                None,
            ),
            ParentNodeClassTuple(nodes.table, ["caption", ""], {}, "</caption>"),
        ]

        # if node is wrapped in a certain type and processed, toggle this
        is_processed = False

        for parent_node_class in parent_node_classes:
            if isinstance(node.parent, parent_node_class.parent_node_type):
                tag, suffix = parent_node_class.args
                self.body.append(
                    self.starttag(
                        node,
                        tag,
                        suffix,
                        empty=False,
                        **parent_node_class.kwargs,
                    ),
                )
                if close_tag:
                    close_tag = parent_node_class.close_tag
                is_processed = True

        # if one of the specific nodes already appended tag, don't re-run
        # since we used a for loop above, we can't elif this
        if not is_processed:
            if isinstance(node.parent, nodes.document):
                self.body.append(self.starttag(node, "h1", "", CLASS="title is-1"))
                close_tag = "</h1>\n"
                self.in_document_title = len(self.body)
            elif isinstance(node.parent, nodes.section):
                # now, handle plain-old headers
                # this is pretty verbose, break it off into another method
                close_tag = self._visit_section_title(node, close_tag)

        self.context.append(close_tag)

    def _visit_section_title(
        self,
        node: nodes.Element,
        close_tag: str | None,
    ) -> str:
        """Our special sauce for section titles.

        Extracted from :meth:`.visit_title` to reduce complexity.

        Parameters
        ----------
        node : :class:`docutils.nodes.title`
            Title node being visited
        close_tag : str
            Close tag (passed in from visit_title)

        Returns
        -------
        str
            Close tag for section title node.
        """
        h_level = self.section_level + self.initial_header_level - 1
        atts: dict[str, str] = {}
        if len(node.parent) >= 2 and isinstance(node.parent[1], nodes.subtitle):
            atts["CLASS"] = "subtitle"

        self.body.append(self.starttag(node, f"h{h_level}", "", empty=False, **atts))
        attrs: dict[str, str] = {}
        if node.hasattr("refid"):
            attrs["class"] = "toc-backref"
            attrs["href"] = "#" + node["refid"]
        if attrs:
            self.body.append(
                self.starttag(nodes.reference(), "a", "", empty=False, **attrs)
            )
            close_tag = f"</a></h{h_level}>\n"
        else:
            close_tag = f"</h{h_level}>\n"
        return close_tag

    def visit_docinfo(self, node: nodes.Element) -> None:
        """Skip docinfo."""
        raise nodes.SkipNode

    def visit_icon(self, node: nodes.decoration) -> None:
        """Open <em> tag."""
        atts = {}
        if "style" in node:
            atts["style"] = node["style"]
        self.body.append(self.starttag(node, "em", "", **atts))

    def depart_icon(self, node: nodes.decoration) -> None:
        """Close <em> tag."""
        self.body.append("</em>")


class DjangoDocutilsWriter(Writer):
    """DjangoDocutils's hand-crafted docutils' writer.

    Example:

    >>> DJANGO_DOCUTILS_LIB_RST = {
    ...    'transforms': [  #: docutils.transforms.Transform class (import string)
    ...        'django_docutils.lib.transforms.xref.XRefTransform'
    ...    ]
    ... }
    """

    #: Settings resolved for the current render, set by
    #: :func:`~django_docutils.lib.publisher.publish_parts_from_doctree` so the
    #: writer applies the same policy as the publisher did before transforms.
    django_docutils_settings: t.Mapping[str, object] | None = None

    def __init__(self) -> None:
        Writer.__init__(self)
        # I'd like to put this into the class attribute, but I think
        # somewhere up the Writer/Translator hierarchy are 'old' python
        # classes. (e.g. Python =< 2.1 classes)
        self.translator_class = DjangoDocutilsHTMLTranslator

    def translate(self) -> None:
        """Sanitize the document, then render it.

        Docutils applies all transforms before calling the writer, so
        sanitizing here guarantees the pass runs after writer transforms
        (including those configured via ``DJANGO_DOCUTILS_LIB_RST``). A
        transform cannot inject raw nodes or unsafe URIs that survive to the
        output. Both passes use the same settings for this render, including
        per-call ``settings_overrides``.
        """
        if self.document is None:
            msg = "The writer requires a document before translation."
            raise ValueError(msg)
        with ExitStack() as restore:
            _sanitize_doctree(self.document, self.django_docutils_settings, restore)
            Writer.translate(self)

    def get_transforms(self) -> list[type[Transform]]:
        """Return transformed required by DjangoDocutilsWriter.

        Adheres to DJANGO_DOCUTILS_LIB_RST settings.
        """
        transforms = Writer.get_transforms(self)

        if not DJANGO_DOCUTILS_LIB_RST:
            return transforms

        if "transforms" in DJANGO_DOCUTILS_LIB_RST:
            for transforms_cls_str in DJANGO_DOCUTILS_LIB_RST["transforms"]:
                transforms += [import_string(transforms_cls_str)]

        return transforms
