"""The published Zigbee2MQTT converter is the template's text without indentation, blank
lines and comment lines (make_z2m_custom_converters.py compact()).

Why: Zigbee2MQTT publishes an external converter's whole text as one retained MQTT message
(zigbee2mqtt/bridge/converters: a JSON list of {name, code}), and a broker may refuse a
message over 1 MB (EMQX's default). With the dimmer boards the readable file passed that.

The other converter tests run the published file in node; the tests that read the
converter's structure read the readable text (generated_converter.py). Here: the two are the
same code, and the published one fits.
"""

import json
import sys
from pathlib import Path

import pytest

from generated_converter import custom_converter_js, published_converter_js

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "helper_scripts"))
from make_z2m_custom_converters import COMPACT_NOTE, compact  # noqa: E402

# Under the 1 MB (1 048 576 bytes) of a broker's limit, with room for the topic and for a
# broker that counts in 1000s. A new board adds about 4 kB: when this fails, make the
# converter's definitions share more (or split the file), do not raise it.
MESSAGE_LIMIT = 1_000_000


def message_size(code: str) -> int:
    """The MQTT payload Zigbee2MQTT publishes for the file (lib/extension/externalJS.ts)."""
    return len(json.dumps([{"name": "switch_custom.js", "code": code}]).encode())


def test_indentation_blank_lines_and_comment_lines_go():
    text = "const a = {\n    b: 1, // kept: code before it\n\n    // gone\n        c: [\n        ],\n};\n"
    assert compact(text) == COMPACT_NOTE + "const a = {\nb: 1, // kept: code before it\nc: [\n],\n};\n"


def test_a_template_literal_over_lines_keeps_its_text():
    """Its lines are content: their indentation, an empty line and a line that begins as a
    comment stay. The code after it is compacted again."""
    literal = "    d: `first\n      - second\n\n    // not a comment\n    last`,\n"
    text = "const a = {\n" + literal + "    // gone\n    e: `one line`,\n};\n"
    assert compact(text) == (COMPACT_NOTE + "const a = {\nd: `first\n      - second\n\n"
                             "    // not a comment\n    last`,\ne: `one line`,\n};\n")


def test_a_literal_that_never_closes_is_an_error():
    with pytest.raises(ValueError):
        compact("const a = `open\n    more\n")


@pytest.mark.parametrize("z2m_v1", [False, True])
def test_the_published_converter_is_the_readable_one_less_comments_and_indentation(z2m_v1):
    """Line by line: every line of the readable text is in the published one, as it is or
    without the white space around it, in order, but for the blank lines and the lines that
    are a comment. Nothing else is gone and nothing is added after the note at the top."""
    published = published_converter_js(z2m_v1)
    assert published.startswith(COMPACT_NOTE)
    left = published[len(COMPACT_NOTE):].split("\n")
    at, dropped = 0, []
    for line in custom_converter_js(z2m_v1).split("\n"):
        if at < len(left) and left[at] in (line, line.strip()) and line.strip():
            at += 1
        else:
            dropped.append(line.strip())
    assert left[at:] == [""]                      # (the end of the last line)
    assert [line for line in dropped if line and not line.startswith("//")] == []
    assert len([line for line in dropped if line.startswith("//")]) > 1000


@pytest.mark.parametrize("z2m_v1", [False, True])
def test_the_published_converter_fits_one_mqtt_message(z2m_v1):
    size = message_size(published_converter_js(z2m_v1))
    assert size < MESSAGE_LIMIT, f"{size} bytes as Zigbee2MQTT publishes it"
    # (what this is for: the readable text does not fit)
    assert message_size(custom_converter_js(z2m_v1)) > 1_048_576
