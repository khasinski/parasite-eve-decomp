"""The USA side of sources that hold both the USA and the JP code."""
from __future__ import annotations

import re


def usa_view(text: str) -> str:
    """Blank the JP side of every VERSION_JP conditional.

    For tools that read C without running the preprocessor. The two sides
    together need not have balanced braces and may declare a name twice.
    Line numbers are kept.
    """
    out = []
    side = None      # which version the current VERSION_JP branch belongs to
    depth = 0        # conditionals nested in it
    for line in text.split("\n"):
        start = re.match(r"\s*#\s*(ifdef|ifndef)\s+VERSION_JP\b", line)
        directive = re.match(r"\s*#\s*(if|else|endif)", line)
        if side is None:
            if start:
                side, depth, line = "JP" if start[1] == "ifdef" else "USA", 0, ""
        elif directive and directive[1] == "if":
            depth += 1
        elif directive and directive[1] == "endif" and depth:
            depth -= 1
        elif directive and directive[1] == "endif":
            side, line = None, ""
        elif directive and depth == 0:
            side, line = "USA" if side == "JP" else "JP", ""
        out.append("" if side == "JP" else line)
    return "\n".join(out)
