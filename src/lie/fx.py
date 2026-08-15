"""The hole the Hollow Purple leaves behind.

A hand-drawn SVG -- one big torn-open black void, its rim ragged and
irregular, nothing else -- encoded as a data URI so it can be injected into
any page (linkedin.com included) without loading an external resource or
fighting CSP. Drawn from scratch rather than using stock art so the repo
stays publishable.
"""

from __future__ import annotations

import base64

_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">
<path d="M166 94 L152 108 L158 126 L142 132 L140 150 L120 146 L112 162
L96 150 L80 158 L72 142 L54 142 L52 124 L36 118 L44 102 L32 88 L48 78
L44 60 L62 56 L68 40 L86 48 L98 34 L112 46 L130 38 L136 54 L154 56
L152 74 L168 80 Z" fill="#000"/>
</svg>"""

HOLE_URI = "data:image/svg+xml;base64," + base64.b64encode(
    _SVG.encode("utf-8")
).decode("ascii")
