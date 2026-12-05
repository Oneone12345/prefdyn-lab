"""零依赖实验结果汇总：CSV + Markdown + SVG 图表。

不引 numpy / matplotlib，是为了让任何装了 Python 3.10+ 的机器都能复现。

SVG 使用自包含样式（不依赖任何宿主 CSS 变量），并带 light/dark 两套配色：
GitHub 把 SVG 当 <img> 渲染，外部 CSS 变量在这里不存在，若沿用 var(--x)
会解析成 unset —— stroke 变成 none，图直接空白。这是发布前必须避开的坑。
"""
import csv
import math
import os

OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "reports")

_SVG_STYLE = """<style>
.ax{stroke:#9ca3af;stroke-width:0.5;fill:none}
.gr{stroke:#d1d5db;stroke-width:0.5;stroke-dasharray:2 4;fill:none}
.tx{fill:#4b5563;font-size:11px;font-family:ui-sans-serif,system-ui,sans-serif}
.leg{fill:#1f2937;font-size:11px;font-family:ui-sans-serif,system-ui,sans-serif}
.s1{stroke:#2563eb;stroke-width:2;fill:none}
.s2{stroke:#dc2626;stroke-width:2;fill:none}
.s3{stroke:#d97706;stroke-width:2;fill:none}
.s4{stroke:#059669;stroke-width:2;fill:none}
@media (prefers-color-scheme: dark){
.ax{stroke:#6b7280}.gr{stroke:#374151}.tx{fill:#9ca3af}.leg{fill:#e5e7eb}
.s1{stroke:#60a5fa}.s2{stroke:#f87171}.s3{stroke:#fbbf24}.s4{stroke:#34d399}
}
</style>"""


def ensure():
    os.makedirs(OUT, exist_ok=True)


def write_csv(name, header, rows):
    ensure()
    with open(os.path.join(OUT, name), "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow([round(v, 6) if isinstance(v, float) else v for v in r])
    return os.path.join(OUT, name)


def md_table(header, rows, fmt=None):
    fmt = fmt or {}
    lines = ["| " + " | ".join(header) + " |", "|" + "---|" * len(header)]
    for r in rows:
        cells = []
        for i, v in enumerate(r):
            if isinstance(v, float):
                cells.append(f"{v:.{fmt.get(i, 4)}f}")
            elif v is None:
                cells.append("—")
            else:
                cells.append(str(v))
        lines.append("| " + " | ".join(cells) + " |")
    return "\n".join(lines)


_GLYPH = "▁▂▃▄▅▆▇█"


def sparkline(values, vmin=None, vmax=None, width=None):
    if not values:
        return ""
    vmin = min(values) if vmin is None else vmin
    vmax = max(values) if vmax is None else vmax
    if vmax - vmin < 1e-12:
        return _GLYPH[0] * len(values)
    out = []
    for v in values:
        idx = int((v - vmin) / (vmax - vmin) * (len(_GLYPH) - 1))
        out.append(_GLYPH[max(0, min(len(_GLYPH) - 1, idx))])
    s = "".join(out)
    if width and len(s) > width:
        step = len(s) / width
        s = "".join(s[int(i * step)] for i in range(width))
    return s


def svg_lines(series, title, width=660, height=300, xlabel="", ylabel=""):
    """series: [(name, xs, ys, dashed)] -> 自包含 SVG（light/dark 自适应）。"""
    pad_l, pad_r, pad_t, pad_b = 62, 150, 22, 42
    pw, ph = width - pad_l - pad_r, height - pad_t - pad_b
    xs_all = [x for _, xs, _, _ in series for x in xs]
    ys_all = [y for _, _, ys, _ in series for y in ys]
    x0, x1 = min(xs_all), max(xs_all)
    y0, y1 = 0.0, (max(ys_all) * 1.08 if ys_all else 1.0)
    if x1 - x0 < 1e-9:
        x1 = x0 + 1

    def X(x):
        return pad_l + (x - x0) / (x1 - x0) * pw

    def Y(y):
        return pad_t + ph - (y - y0) / (y1 - y0) * ph

    parts = [
        f'<svg viewBox="0 0 {width} {height}" width="{width}" '
        f'xmlns="http://www.w3.org/2000/svg" role="img">',
        f"<title>{title}</title>",
        _SVG_STYLE,
        f'<line class="ax" x1="{pad_l}" y1="{pad_t+ph}" x2="{pad_l+pw}" y2="{pad_t+ph}"/>',
        f'<line class="ax" x1="{pad_l}" y1="{pad_t}" x2="{pad_l}" y2="{pad_t+ph}"/>',
    ]
    for frac in (0, 0.5, 1.0):
        yy = y0 + (y1 - y0) * frac
        py = Y(yy)
        parts.append(f'<line class="gr" x1="{pad_l}" y1="{py:.1f}" x2="{pad_l+pw}" y2="{py:.1f}"/>')
        parts.append(f'<text class="tx" x="{pad_l-8}" y="{py+4:.1f}" text-anchor="end">{yy:.2f}</text>')

    for i, (name, xs, ys, dashed) in enumerate(series):
        cls = f"s{i % 4 + 1}"
        pts = " ".join(f"{X(x):.1f},{Y(y):.1f}" for x, y in zip(xs, ys))
        dash = ' stroke-dasharray="5 4"' if dashed else ""
        parts.append(f'<polyline class="{cls}" points="{pts}"{dash} stroke-linejoin="round"/>')
        ly = pad_t + 6 + i * 17
        parts.append(f'<line class="{cls}" x1="{pad_l+pw+14}" y1="{ly}" '
                     f'x2="{pad_l+pw+32}" y2="{ly}"{dash}/>')
        parts.append(f'<text class="leg" x="{pad_l+pw+38}" y="{ly+4}">{name}</text>')

    parts.append(f'<text class="tx" x="{pad_l+pw/2}" y="{height-10}" '
                 f'text-anchor="middle">{xlabel}</text>')
    parts.append(f'<text class="tx" x="{pad_l-46}" y="{pad_t-8}">{ylabel}</text>')
    parts.append("</svg>")
    return "\n".join(parts)


def save_svg(name, content):
    ensure()
    path = os.path.join(OUT, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path
