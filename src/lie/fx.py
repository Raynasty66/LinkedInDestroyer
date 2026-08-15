"""The hole the Hollow Purple leaves behind.

A hand-drawn SVG -- jagged black blob with radiating cracks -- encoded as a
data URI so it can be injected into any page (linkedin.com included) without
loading an external resource or fighting CSP. Drawn from scratch rather than
using stock art so the repo stays publishable.
"""

from __future__ import annotations

import base64

_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">
<path d="M158 98 L152 114 L154 124 L142 136 L130 140 L120 152 L104 150
L96 158 L82 150 L70 148 L60 136 L50 128 L48 112 L42 104 L46 90 L52 78
L62 66 L76 58 L84 48 L98 46 L110 40 L122 50 L136 54 L146 68 L150 80
Z" fill="#000"/>
<path d="M158 98 L174 94 L188 86 M174 94 L184 102 L196 100
M110 40 L108 26 L98 16 M108 26 L118 14
M42 104 L26 108 L12 104 M26 108 L20 122
M96 158 L94 172 L84 182 M94 172 L104 184
M60 136 L46 148 M46 148 L32 150 M46 148 L50 162
M146 68 L158 58 M158 58 L168 60 M158 58 L156 46" stroke="#000"
stroke-width="2.5" fill="none" stroke-linecap="round"/>
<path d="M130 140 L138 150 M52 78 L40 72 M122 50 L126 38" stroke="#000"
stroke-width="1.2" fill="none" stroke-linecap="round"/>
</svg>"""

HOLE_URI = "data:image/svg+xml;base64," + base64.b64encode(
    _SVG.encode("utf-8")
).decode("ascii")
