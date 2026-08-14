"""The hole the Hollow Purple leaves behind.

A hand-drawn SVG -- jagged black blob with radiating cracks -- encoded as a
data URI so it can be injected into any page (linkedin.com included) without
loading an external resource or fighting CSP. Drawn from scratch rather than
using stock art so the repo stays publishable.
"""

from __future__ import annotations

import base64

_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200">
<path d="M156 100 L149 118 L144 137 L125 143 L110 154 L91 150 L72 149
L62 132 L48 119 L48 100 L46 81 L62 68 L73 52 L91 50 L110 45 L126 55
L144 63 L148 83 Z" fill="#000"/>
<path d="M156 100 L170 97 L180 101 L192 97 M149 118 L163 126 L170 138
M144 137 L158 150 L162 163 M110 154 L114 170 L110 183 M91 150 L86 167
M62 132 L48 143 L38 142 M48 100 L32 103 L22 99 L12 102 M46 81 L30 74
M62 68 L50 54 L46 42 M91 50 L87 33 L91 22 M110 45 L116 28
M144 63 L157 52 L168 50" stroke="#000" stroke-width="2"
fill="none" stroke-linecap="round"/>
<path d="M148 83 L162 77 M72 149 L66 162 M126 55 L132 40 M48 119 L34 124
M125 143 L131 156 M73 52 L64 44" stroke="#000" stroke-width="1"
fill="none" stroke-linecap="round"/>
</svg>"""

HOLE_URI = "data:image/svg+xml;base64," + base64.b64encode(
    _SVG.encode("utf-8")
).decode("ascii")
