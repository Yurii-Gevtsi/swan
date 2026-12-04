"""Signs that a text string was broken by a wrong text encoding.

Two kinds of damage reach the data:

* mojibake: UTF-8 text read as cp1251 or latin-1 ("Р—Р°РІРѕРґ", "Ð—Ð°"), and
  U+FFFD, the replacement character left by undecodable bytes;
* lost letters: text passed through a code page that has no Cyrillic (for
  example inline in a Windows PowerShell 5.1 command line) comes out with every
  letter replaced by "?". Any run of three question marks is that damage: real
  prose and identifiers never contain "???".

Every gate that accepts or publishes text (weekly import, economic layers,
localization and package validation) uses this one check.
"""

from __future__ import annotations

import re
from typing import Any, Iterator

# Characters that follow "Р"/"С" when UTF-8 Cyrillic is read as cp1251. These
# pairs do not occur in real Ukrainian/Russian prose. Legitimate "В»" (a Cyrillic
# letter before a closing guillemet, e.g. «СПЛАВ») is excluded on purpose.
_MOJI_AFTER_R_S = (
    " ¤’‚„†‡…‰"
    "ЎўЋ“”•–—"
    "ѓѕџ™ЂЏ"
)
MOJIBAKE = re.compile(
    "[РС][" + _MOJI_AFTER_R_S + "]"  # UTF-8 read as cp1251
    "|[ÐÃ][\u0080-¿]"           # UTF-8 read as latin-1
    "|�"                                   # undecodable bytes
)
LOST_LETTERS = re.compile(r"\?{3,}")


def text_damage(value: Any) -> str | None:
    """Why `value` looks broken by an encoding error, or None for sound text."""
    if not isinstance(value, str):
        return None
    if LOST_LETTERS.search(value):
        return "letters lost as '???' (text passed through a non-UTF-8 code page)"
    if MOJIBAKE.search(value):
        return "mojibake (UTF-8 read as cp1251/latin-1, or undecodable bytes)"
    return None


def find_damage(node: Any, path: str = "$") -> Iterator[tuple[str, str, str]]:
    """Every damaged string in a JSON tree: (path, value, reason)."""
    if isinstance(node, dict):
        for key, value in node.items():
            yield from find_damage(value, f"{path}.{key}")
    elif isinstance(node, list):
        for index, value in enumerate(node):
            yield from find_damage(value, f"{path}[{index}]")
    else:
        reason = text_damage(node)
        if reason:
            yield path, node, reason
