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
<path d="M178 100 L150 112 L173 142 L136 132 L140 157 L111 143
L103 182 L93 160 L74 171 L73 132 L47 143 L26 130 L55 108 L28 96
L52 86 L28 62 L60 62 L58 38 L85 58 L88 16 L104 42 L123 28 L128 61
L159 46 L149 74 L171 81 Z" fill="#000"/>
</svg>"""

HOLE_URI = "data:image/svg+xml;base64," + base64.b64encode(
    _SVG.encode("utf-8")
).decode("ascii")
