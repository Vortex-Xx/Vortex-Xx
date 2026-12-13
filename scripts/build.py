#!/usr/bin/env python3
"""Compiles every graphic on the Vortex-Xx profile README.

Static pieces (header, about, work, toolkit, contact, colophon) and the live 04 — Pulse chart
are drawn as SVG with real type: Instrument Serif, Archivo Black and JetBrains Mono, fetched from
Fontsource and subset per file to the exact glyphs used. Output goes to dist/ and is published to
the `output` branch by .github/workflows/pulse.yml.

    GITHUB_TOKEN=... python3 scripts/build.py Vortex-Xx
    python3 scripts/build.py Vortex-Xx --fake     # offline, with random contribution data
"""
import datetime as dt, json, random, sys

import base64, html, io, os, re, urllib.request
from fontTools import subset
from fontTools.ttLib import TTFont

FONT_URLS = {
    "serif": "@fontsource/instrument-serif@5.3.1/files/instrument-serif-latin-400-italic.woff2",
    "black": "@fontsource/archivo@5.3.1/files/archivo-latin-900-normal.woff2",
    "mono": "@fontsource/jetbrains-mono@5.3.1/files/jetbrains-mono-latin-500-normal.woff2",
}
CACHE = os.environ.get("FONT_DIR", ".fonts")
FONT_SRC = {}
for _k, _u in FONT_URLS.items():
    _p = os.path.join(CACHE, os.path.basename(_u))
    if not os.path.exists(_p):
        os.makedirs(CACHE, exist_ok=True)
        urllib.request.urlretrieve("https://cdn.jsdelivr.net/npm/" + _u, _p)
    FONT_SRC[_k] = _p
FAMILY = {"serif": "IS", "black": "AB", "mono": "JM"}

# Two complete themes. The README serves one or the other with <picture> + prefers-color-scheme,
# so dark-mode visitors get a page that melts into GitHub's own canvas instead of a glaring slab.
THEMES = {
    "light": dict(PAPER="#F1EEE6", INK="#111111", SIGNAL="#FF4F00", MUTE="#8A857B", RULE="#CFC9BC", GRID="#E5E0D5",
                  BAND_BG="#111111", BAND_FG="#F1EEE6", BAND_SEP="#FF4F00", RAISED="#111111", RAISED_FG="#F1EEE6",
                  SHADES=["#FF4F00", "#111111", "#45423D", "#77736B", "#A39E93", "#C9C3B6"]),
    "dark": dict(PAPER="#0D1117", INK="#ECE7DC", SIGNAL="#FF5A1F", MUTE="#8C877D", RULE="#2A3038", GRID="#141A22",
                 BAND_BG="#FF5A1F", BAND_FG="#0D1117", BAND_SEP="#0D1117", RAISED="#161B22", RAISED_FG="#ECE7DC",
                 SHADES=["#FF5A1F", "#ECE7DC", "#B9B3A7", "#8C877D", "#5F5B54", "#3B3934"]),
}


def use_theme(name):
    globals().update(THEMES[name])
    globals()["OUT"] = os.path.join("dist", name)


use_theme("light")


def esc(s):
    return html.escape(s, quote=False)


def _subset_b64(key, chars):
    o = subset.Options(); o.flavor = "woff2"; o.layout_features = ["kern", "liga"]
    f = subset.load_font(FONT_SRC[key], o)
    s = subset.Subsetter(o); s.populate(text=chars + " "); s.subset(f)
    buf = io.BytesIO(); subset.save_font(f, buf, o)
    return base64.b64encode(buf.getvalue()).decode()


def font_css(svg_body):
    """Subset each family to exactly the characters appearing inside elements of that class."""
    css = []
    for key, fam in FAMILY.items():
        chars = set()
        for m in re.finditer(r'<(text|textPath|tspan)[^>]*class="[^"]*\b%s\b[^"]*"[^>]*>(.*?)</\1>' % key, svg_body, re.S):
            inner = re.sub(r"<[^>]+>", "", m.group(2))
            chars |= set(html.unescape(inner))
        if not chars:
            continue
        b64 = _subset_b64(key, "".join(sorted(chars)))
        css.append(f"@font-face{{font-family:{fam};src:url(data:font/woff2;base64,{b64}) format('woff2')}}")
        css.append(f".{key}{{font-family:{fam},{'serif' if key=='serif' else 'monospace' if key=='mono' else 'sans-serif'}}}")
    return "".join(css)


def svg(w, h, body, extra_css=""):
    css = font_css(body)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{w}" height="{h}" viewBox="0 0 {w} {h}">'
            f'<style>{css}{extra_css}</style>{body}</svg>')


def grid(w, h, cols=12, margin=40):
    step = (w - 2 * margin) / cols
    return "".join(f'<line x1="{margin + i*step:.1f}" y1="0" x2="{margin + i*step:.1f}" y2="{h}" stroke="{GRID}" stroke-width="1"/>' for i in range(cols + 1))


def label(x, y, num, name, color=None):
    color = color or INK
    return (f'<text x="{x}" y="{y}" class="mono" font-size="12" letter-spacing="2" fill="{color}">'
            f'<tspan class="mono" fill="{SIGNAL}">{num}</tspan>  —  {esc(name)}</text>')


# Shared one-shot entrance: things rise out of a baseline mask, staggered.
ENTRANCE_CSS = """
.rise{transform-box:fill-box;animation:rise 1.1s cubic-bezier(.2,.8,.1,1) both}
@keyframes rise{from{transform:translateY(105%)}to{transform:translateY(0)}}
.fade{animation:fade .9s ease both}
@keyframes fade{from{opacity:0;transform:translateY(8px)}to{opacity:1;transform:none}}
.draw{transform-box:fill-box;transform-origin:left;animation:draw 1.2s cubic-bezier(.6,0,.2,1) both}
@keyframes draw{from{transform:scaleX(0)}to{transform:scaleX(1)}}
"""


def save(path, content):
    path = os.path.join(OUT, os.path.basename(path))
    os.makedirs(OUT, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    print(os.path.basename(path), len(content))


_FONTS = {}


def measure(key, text, size, spacing=0.0):
    if key not in _FONTS:
        _FONTS[key] = TTFont(FONT_SRC[key])
    f = _FONTS[key]
    cmap, hmtx, upm = f.getBestCmap(), f["hmtx"], f["head"].unitsPerEm
    w = 0
    for ch in text:
        g = cmap.get(ord(ch))
        w += hmtx[g][0] if g else upm * 0.5
    return w * size / upm + spacing * len(text)


def has_glyph(key, ch):
    measure(key, "a", 10)
    return ord(ch) in _FONTS[key].getBestCmap()



W = 1000


def arrow(x, y, s=1.0, color=INK, sw=3, cls=""):
    """North-east arrow drawn as a path (no font glyph needed)."""
    d = f"M{x} {y+40*s} L{x+40*s} {y} M{x+12*s} {y} L{x+40*s} {y} L{x+40*s} {y+28*s}"
    return f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{sw}" stroke-linecap="square" class="{cls}"/>'


# ───────────────────────── HEADER ─────────────────────────
def header():
    H = 600
    body = [f'<rect width="{W}" height="{H}" fill="{PAPER}"/>', grid(W, H - 72)]
    # meta row
    body.append(f'<text x="40" y="44" class="mono fade" font-size="12" letter-spacing="2" fill="{INK}" style="animation-delay:.05s">VORTEX-XX  /  PROFILE  /  README.MD</text>')
    body.append(f'<text x="960" y="44" text-anchor="end" class="mono fade" font-size="12" letter-spacing="2" fill="{INK}" style="animation-delay:.1s">DHAKA  ·  23.81°N  90.41°E</text>')
    body.append(f'<rect x="40" y="60" width="920" height="1.5" fill="{INK}" class="draw" style="animation-delay:.1s"/>')
    body.append(f'<text x="40" y="96" class="mono fade" font-size="11" letter-spacing="2" fill="{MUTE}" style="animation-delay:.6s">FIG. 01 — A FULL-STACK ENGINEER, PHOTOGRAPHED IN TYPE</text>')

    # name, rising out of masks
    body.append(f'<clipPath id="m1"><rect x="0" y="100" width="{W}" height="230"/></clipPath>')
    body.append(f'<g clip-path="url(#m1)"><text x="30" y="282" class="serif rise" font-size="200" fill="{INK}" style="animation-delay:.2s">Shahriar</text></g>')
    mw = measure("black", "MAHIR", 196)
    body.append(f'<clipPath id="m2"><rect x="0" y="320" width="{W}" height="196"/></clipPath>')
    body.append(f'<g clip-path="url(#m2)"><text x="{962 - mw - 52:.0f}" y="500" class="black rise" font-size="196" letter-spacing="-4" fill="{INK}" style="animation-delay:.38s">MAHIR<tspan class="black" fill="{SIGNAL}">.</tspan></text></g>')

    # definition line between the two words
    body.append(f'<text x="40" y="330" class="serif fade" font-size="22" fill="{MUTE}" style="animation-delay:.9s">(n.) final-year CSE at AUST. Builds the backend, the frontend, and the bit that thinks.</text>')

    # rotating badge
    ring = "FULL-STACK ENGINEER * .NET * REACT * ML * "
    r = 74
    circ = 2 * 3.14159 * r
    body.append(f'''<g transform="translate(850 178)"><g class="fade" style="animation-delay:1s">
<circle r="96" fill="none" stroke="{INK}" stroke-width="1.5"/>
<circle r="44" fill="{SIGNAL}"/>
<g transform="translate(-14 -14) scale(.7)">{arrow(0, 0, 1, INK, 4.5)}</g>
<g class="spin"><path id="ring" d="M -{r} 0 a {r} {r} 0 1 1 {2*r} 0 a {r} {r} 0 1 1 -{2*r} 0" fill="none"/>
<text class="mono" font-size="13.5" letter-spacing="2.2" fill="{INK}"><textPath xlink:href="#ring" href="#ring" class="mono" textLength="{circ - 6:.0f}" lengthAdjust="spacing">{esc(ring)}</textPath></text></g>
</g></g>''')

    # ticker band
    items = ["ASP.NET Core", "C#", "React", "TypeScript", "EF Core", "SQL", "Python", "TensorFlow", "Hugging Face", "LangChain", "BERT", "YOLO", "FastAPI", "Tailwind", "Flutter"]
    size = 24
    spans, x = [], 0
    for it in items:
        spans.append((it.upper(), BAND_FG)); spans.append(("  *  ", BAND_SEP))
    one = "".join(s for s, _ in spans)
    copy_w = measure("black", one, size)
    tsp = "".join(f'<tspan class="black" fill="{c}">{esc(s)}</tspan>' for s, c in spans)
    by = H - 72
    body.append(f'<rect x="0" y="{by}" width="{W}" height="72" fill="{BAND_BG}"/>')
    body.append(f'<g class="tick"><text x="0" y="{by+45}" class="black" font-size="{size}" xml:space="preserve">{tsp}</text>'
                f'<text x="{copy_w:.1f}" y="{by+45}" class="black" font-size="{size}" xml:space="preserve">{tsp}</text>'
                f'<text x="{2*copy_w:.1f}" y="{by+45}" class="black" font-size="{size}" xml:space="preserve">{tsp}</text></g>')

    css = ENTRANCE_CSS + f"""
.spin{{animation:spin 22s linear infinite}}
@keyframes spin{{to{{transform:rotate(360deg)}}}}
.tick{{animation:tick 38s linear infinite}}
@keyframes tick{{to{{transform:translateX(-{copy_w:.1f}px)}}}}
"""
    save(f"{OUT}/header.svg", svg(W, H, "".join(body), css))


# ───────────────────────── ABOUT ─────────────────────────
def about():
    H = 420
    b = [f'<rect width="{W}" height="{H}" fill="{PAPER}"/>', grid(W, H)]
    b.append(label(40, 48, "01", "ABOUT"))
    b.append(f'<rect x="40" y="64" width="920" height="1.5" fill="{INK}" class="draw"/>')
    facts = [("ROLE", "Full-stack engineer"), ("BASE", "Dhaka, Bangladesh"), ("STUDY", "CSE, AUST — final year"), ("IN THE LAB", "BERT · YOLO · LangChain"), ("ALIAS", "Vortex-Xx")]
    for i, (k, v) in enumerate(facts):
        y = 108 + i * 60
        b.append(f'<rect x="40" y="{y-22}" width="230" height="1" fill="{RULE}" class="draw" style="animation-delay:{.15+i*.08:.2f}s"/>')
        b.append(f'<text x="40" y="{y}" class="mono fade" font-size="10.5" letter-spacing="2" fill="{MUTE}" style="animation-delay:{.2+i*.08:.2f}s">{k}</text>')
        b.append(f'<text x="40" y="{y+22}" class="mono fade" font-size="14" fill="{INK}" style="animation-delay:{.25+i*.08:.2f}s">{esc(v)}</text>')
    lines = ["I build backends that don’t flinch,", "frontends that don’t lag, and models", "that actually leave the notebook."]
    size = 46
    while max(measure("serif", l, size) for l in lines) > 620:
        size -= 1
    for i, l in enumerate(lines):
        y = 140 + i * (size * 1.18)
        b.append(f'<clipPath id="a{i}"><rect x="320" y="{y-size}" width="660" height="{size*1.3:.0f}"/></clipPath>')
        b.append(f'<g clip-path="url(#a{i})"><text x="330" y="{y:.0f}" class="serif rise" font-size="{size}" fill="{INK}" style="animation-delay:{.3+i*.12:.2f}s">{esc(l)}</text></g>')
    b.append(f'<text x="330" y="{140 + 3*size*1.18 + 18:.0f}" class="mono fade" font-size="12" letter-spacing="1" fill="{MUTE}" style="animation-delay:1s">— and I’d rather ship it than slide-deck it.</text>')
    b.append(f'<rect x="330" y="{140 + 3*size*1.18 - 20:.0f}" width="54" height="4" fill="{SIGNAL}" class="draw" style="animation-delay:.9s"/>')
    save(f"{OUT}/about.svg", svg(W, H, "".join(b), ENTRANCE_CSS))


# ───────────────────────── WORK ROWS ─────────────────────────
def work(fname, num, title, desc, tags, section=False, footnote=None):
    top = 70 if section else 0
    H = 250 + top + (54 if footnote else 0)
    b = [f'<rect width="{W}" height="{H}" fill="{PAPER}"/>', grid(W, H)]
    if section:
        b.append(label(40, 48, "02", "SELECTED WORK"))
        b.append(f'<rect x="40" y="64" width="920" height="1.5" fill="{INK}" class="draw"/>')
    else:
        b.append(f'<rect x="40" y="0" width="920" height="1" fill="{RULE}"/>')
    y = top + 120
    b.append(f'<text x="40" y="{y}" class="black fade" font-size="64" fill="{SIGNAL}" letter-spacing="-2">{num}</text>')
    b.append(f'<clipPath id="t"><rect x="150" y="{y-92}" width="700" height="112"/></clipPath>')
    b.append(f'<g clip-path="url(#t)"><text x="160" y="{y}" class="serif rise" font-size="92" fill="{INK}" style="animation-delay:.15s">{esc(title)}</text></g>')
    tw = measure("serif", title, 92)
    b.append(f'<rect x="162" y="{y+14}" width="{tw-10:.0f}" height="3" fill="{SIGNAL}" class="draw" style="animation-delay:.55s"/>')
    for i, l in enumerate(desc):
        b.append(f'<text x="160" y="{y+50+i*20}" class="mono fade" font-size="13" fill="{INK}" style="animation-delay:{.5+i*.06:.2f}s">{esc(l)}</text>')
    b.append(f'<text x="960" y="{y+50}" text-anchor="end" class="mono fade" font-size="11" letter-spacing="2" fill="{MUTE}" style="animation-delay:.7s">{esc("  /  ".join(tags))}</text>')
    b.append(f'<text x="960" y="{y+70}" text-anchor="end" class="mono fade" font-size="11" letter-spacing="2" fill="{INK}" style="animation-delay:.75s">VIEW REPOSITORY</text>')
    b.append(f'<g transform="translate(902 {y-62})"><g class="nudge">{arrow(0, 0, 1.4, INK, 5)}</g></g>')
    if footnote:
        fy = H - 30
        b.append(f'<rect x="40" y="{fy-24}" width="920" height="1" fill="{RULE}" class="draw" style="animation-delay:.8s"/>')
        b.append(f'<text x="40" y="{fy}" class="mono fade" font-size="11" letter-spacing="1.5" fill="{MUTE}" style="animation-delay:.9s"><tspan class="mono" fill="{SIGNAL}">ALSO ON THE BENCH  —  </tspan>{esc(footnote)}</text>')
    css = ENTRANCE_CSS + ".nudge{animation:nudge 2.4s cubic-bezier(.6,0,.2,1) infinite}@keyframes nudge{0%,55%,100%{transform:none}70%{transform:translate(7px,-7px)}}"
    save(f"{OUT}/{fname}", svg(W, H, "".join(b), css))


# ───────────────────────── TOOLKIT ─────────────────────────
def toolkit():
    H = 350
    b = [f'<rect width="{W}" height="{H}" fill="{PAPER}"/>', grid(W, H)]
    b.append(label(40, 48, "03", "TOOLKIT"))
    b.append(f'<rect x="40" y="64" width="920" height="1.5" fill="{INK}" class="draw"/>')
    cols = [("BACKEND", ["C#", "ASP.NET Core", "EF Core", "SQL"]),
            ("FRONTEND", ["React", "TypeScript", "Tailwind", "Flutter"]),
            ("DATA & ML", ["Python", "TensorFlow", "Hugging Face", "LangChain"]),
            ("TOOLS", ["Git", "Visual Studio", "Postman", "Linux"])]
    for c, (head, items) in enumerate(cols):
        x = 40 + c * 230
        b.append(f'<text x="{x}" y="108" class="mono fade" font-size="11" letter-spacing="2" fill="{SIGNAL}" style="animation-delay:{.1+c*.08:.2f}s">{esc(head)}</text>')
        for i, it in enumerate(items):
            y = 158 + i * 44
            b.append(f'<rect x="{x}" y="{y-34}" width="200" height="1" fill="{RULE}" class="draw" style="animation-delay:{.15+c*.08+i*.05:.2f}s"/>')
            b.append(f'<text x="{x}" y="{y}" class="serif fade" font-size="32" fill="{INK}" style="animation-delay:{.2+c*.08+i*.06:.2f}s">{esc(it)}</text>')
    save(f"{OUT}/toolkit.svg", svg(W, H, "".join(b), ENTRANCE_CSS))


# ───────────────────────── CONTACT ─────────────────────────
def contact_label():
    H = 80
    b = [f'<rect width="{W}" height="{H}" fill="{PAPER}"/>', grid(W, H)]
    b.append(label(40, 48, "06", "CONTACT"))
    b.append(f'<rect x="40" y="64" width="920" height="1.5" fill="{INK}" class="draw"/>')
    save(f"{OUT}/contact.svg", svg(W, H, "".join(b), ENTRANCE_CSS))


def link(fname, word, caption, invert=False):
    Wl, H = 490, 150
    bg, fg = (RAISED, RAISED_FG) if invert else (PAPER, INK)
    b = [f'<rect width="{Wl}" height="{H}" fill="{bg}"/>',
         f'<rect x="0.75" y="0.75" width="{Wl-1.5}" height="{H-1.5}" fill="none" stroke="{INK}" stroke-width="1.5"/>']
    b.append(f'<text x="28" y="38" class="mono" font-size="11" letter-spacing="2" fill="{SIGNAL}">{esc(caption)}</text>')
    b.append(f'<text x="26" y="118" class="serif" font-size="72" fill="{fg}">{esc(word)}</text>')
    b.append(f'<g transform="translate(410 58)"><g class="nudge">{arrow(0, 0, 1.1, SIGNAL, 5)}</g></g>')
    css = ".nudge{animation:nudge 2.4s cubic-bezier(.6,0,.2,1) infinite}@keyframes nudge{0%,55%,100%{transform:none}70%{transform:translate(6px,-6px)}}"
    save(f"{OUT}/{fname}", svg(Wl, H, "".join(b), css))


# ───────────────────────── COLOPHON ─────────────────────────
def colophon():
    H = 170
    b = [f'<rect width="{W}" height="{H}" fill="{RAISED}"/>']
    b.append(f'<text x="40" y="48" class="mono" font-size="11" letter-spacing="2" fill="{MUTE}"><tspan class="mono" fill="{SIGNAL}">07</tspan>  —  COLOPHON</text>')
    b.append(f'<text x="40" y="112" class="serif" font-size="56" fill="{RAISED_FG}">Thanks for reading<tspan class="serif" fill="{SIGNAL}">.</tspan></text>')
    b.append(f'<text x="960" y="96" text-anchor="end" class="mono" font-size="11" letter-spacing="1.5" fill="{RAISED_FG}">SET IN INSTRUMENT SERIF, ARCHIVO &amp; JETBRAINS MONO.</text>')
    b.append(f'<text x="960" y="116" text-anchor="end" class="mono" font-size="11" letter-spacing="1.5" fill="{MUTE}">EVERY GRAPHIC HERE IS HAND-WRITTEN SVG. NO TEMPLATES.</text>')
    b.append(f'<rect x="948" y="136" width="12" height="12" fill="{SIGNAL}"><animate attributeName="opacity" values="1;0;1" dur="1.2s" calcMode="discrete" repeatCount="indefinite"/></rect>')
    save(f"{OUT}/colophon.svg", svg(W, H, "".join(b)))



def build_static():
    header()
    about()
    work("work-carbonbill.svg", "01", "CarbonBill",
         ["Carbon accounting for SMEs, straight from the paperwork.", "Bills, fuel receipts & invoices in — OCR + emission", "factors out — a carbon report with cheapest-first cuts."],
         ["ASP.NET CORE", "SQLITE", "OCR"], section=True)
    work("work-grindset.svg", "02", "GrindSet",
         ["A multi-tenant, role-based ERP: SuperAdmin, Company,", "PM and Employee — approval workflows, projects, tasks", "and finance, all behind JWT. Three tiers, done properly."],
         [".NET API", "REACT", "TAILWIND", "JWT"],
     footnote="BERT QA ON SQUAD  ·  YOLO FINE-TUNING  ·  IMDB SENTIMENT  ·  HEART-DISEASE API (FASTAPI + DOCKER)")
    toolkit()
    contact_label()
    link("link-linkedin.svg", "LinkedIn", "ELSEWHERE — /IN/SHAHRIAR-MAHIR")
    link("link-email.svg", "Email", "INBOX — SAY HELLO", invert=True)
    colophon()


QUERY = """
query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC) {
      nodes { languages(first: 10, orderBy: {field: SIZE, direction: DESC}) { edges { size node { name } } } }
    }
  }
}"""


def fetch(login):
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=json.dumps({"query": QUERY, "variables": {"login": login}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json", "User-Agent": "pulse-readme"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.load(r)
    if "errors" in data:
        raise SystemExit(f"GraphQL error: {data['errors']}")
    u = data["data"]["user"]
    cal = u["contributionsCollection"]["contributionCalendar"]
    days = [(d["date"], d["contributionCount"]) for w in cal["weeks"] for d in w["contributionDays"]]
    langs = {}
    for repo in u["repositories"]["nodes"]:
        for e in repo["languages"]["edges"]:
            langs[e["node"]["name"]] = langs.get(e["node"]["name"], 0) + e["size"]
    return cal["totalContributions"], days, langs


def fake():
    random.seed(3)
    start = dt.date.today() - dt.timedelta(days=370)
    days = []
    for i in range(371):
        d = start + dt.timedelta(days=i)
        burst = 1 if random.random() < 0.55 else 0
        days.append((d.isoformat(), burst * random.choice([1, 1, 2, 3, 4, 6, 9, 14])))
    langs = {"C#": 820000, "TypeScript": 410000, "Python": 300000, "JavaScript": 190000, "CSS": 90000, "HTML": 60000, "Dart": 30000}
    return sum(c for _, c in days), days, langs


def streaks(days):
    counts = [c for _, c in days]
    longest = run = 0
    for c in counts:
        run = run + 1 if c else 0
        longest = max(longest, run)
    i = len(counts) - 1
    if i >= 0 and counts[i] == 0:  # today isn't over yet
        i -= 1
    current = 0
    while i >= 0 and counts[i]:
        current += 1; i -= 1
    return current, longest


def render(login, total, days, langs):
    W, H = 1000, 640
    current, longest = streaks(days)
    best_date, best = max(days, key=lambda d: d[1]) if days else ("", 0)
    wk = [0] * 7
    for d, c in days:
        wk[dt.date.fromisoformat(d).weekday()] += c
    weekday = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"][wk.index(max(wk))] if total else "—"
    best_txt = dt.date.fromisoformat(best_date).strftime("%b %d").upper() if best_date else "—"

    b = [f'<rect width="{W}" height="{H}" fill="{PAPER}"/>']
    step = 920 / 12
    b += [f'<line x1="{40+i*step:.1f}" y1="0" x2="{40+i*step:.1f}" y2="{H}" stroke="{GRID}"/>' for i in range(13)]
    b.append(f'<text x="40" y="48" class="mono" font-size="12" letter-spacing="2" fill="{INK}"><tspan class="mono" fill="{SIGNAL}">04</tspan>  —  PULSE</text>')
    b.append(f'<text x="960" y="48" text-anchor="end" class="mono" font-size="11" letter-spacing="2" fill="{MUTE}">LIVE FROM THE GITHUB API  ·  REDRAWN DAILY</text>')
    b.append(f'<rect x="40" y="64" width="920" height="1.5" fill="{INK}" class="draw"/>')

    # headline number
    b.append(f'<clipPath id="n"><rect x="0" y="90" width="600" height="150"/></clipPath>')
    b.append(f'<g clip-path="url(#n)"><text x="34" y="226" class="black rise" font-size="150" letter-spacing="-6" fill="{INK}">{total:,}<tspan class="black" fill="{SIGNAL}">.</tspan></text></g>')
    b.append(f'<text x="40" y="270" class="serif fade" font-size="28" fill="{INK}" style="animation-delay:.4s">contributions in the last twelve months</text>')

    stats = [("CURRENT STREAK", f"{current} day{'s' if current != 1 else ''}"),
             ("LONGEST STREAK", f"{longest} day{'s' if longest != 1 else ''}"),
             ("BUSIEST DAY", f"{best} on {best_txt}"),
             ("MOST ACTIVE ON", weekday)]
    for i, (k, v) in enumerate(stats):
        y = 112 + i * 44
        b.append(f'<rect x="640" y="{y-18}" width="320" height="1" fill="{RULE}" class="draw" style="animation-delay:{.2+i*.08:.2f}s"/>')
        b.append(f'<text x="640" y="{y+6}" class="mono fade" font-size="10.5" letter-spacing="2" fill="{MUTE}" style="animation-delay:{.25+i*.08:.2f}s">{k}</text>')
        b.append(f'<text x="960" y="{y+9}" text-anchor="end" class="serif fade" font-size="26" fill="{INK}" style="animation-delay:{.3+i*.08:.2f}s">{esc(v)}</text>')

    # weekly bars
    weeks = [days[i:i + 7] for i in range(0, len(days), 7)][-53:]
    sums = [sum(c for _, c in w) for w in weeks]
    mx = max(sums) or 1
    top, base = 330, 460
    bw = 920 / len(weeks)
    peak = sums.index(mx)
    b.append(f'<text x="40" y="{top-14}" class="mono" font-size="10.5" letter-spacing="2" fill="{MUTE}">COMMITS, PRS, ISSUES &amp; REVIEWS — PER WEEK</text>')
    for i, s in enumerate(sums):
        h = max(2, (base - top) * s / mx)
        x = 40 + i * bw
        col = SIGNAL if i == peak and s else (INK if s else RULE)
        b.append(f'<rect x="{x+1:.1f}" y="{base-h:.1f}" width="{bw-3:.1f}" height="{h:.1f}" fill="{col}" class="grow" style="animation-delay:{.3+i*.018:.3f}s"/>')
    b.append(f'<rect x="40" y="{base}" width="920" height="1.5" fill="{INK}"/>')
    if sums[peak]:
        px = 40 + peak * bw + bw / 2
        b.append(f'<text x="{min(max(px, 70), 930):.0f}" y="{base - (base-top) - 8}" text-anchor="middle" class="mono fade" font-size="10" letter-spacing="1" fill="{SIGNAL}" style="animation-delay:1.4s">PEAK {mx}</text>')
    seen = set()
    for i, w in enumerate(weeks):
        d = dt.date.fromisoformat(w[0][0])
        key = (d.year, d.month)
        if d.day <= 7 and key not in seen and 40 + i * bw < 925:
            seen.add(key)
            b.append(f'<text x="{40 + i*bw + 1:.1f}" y="{base+18}" class="mono" font-size="10" letter-spacing="1" fill="{MUTE}">{d.strftime("%b").upper()}</text>')

    # languages
    ly = 530
    tot = sum(langs.values()) or 1
    top_langs = sorted(langs.items(), key=lambda kv: -kv[1])
    if len(top_langs) > 6:
        rest = sum(v for _, v in top_langs[5:])
        top_langs = top_langs[:5] + [("Other", rest)]
    b.append(f'<text x="40" y="{ly-16}" class="mono" font-size="10.5" letter-spacing="2" fill="{MUTE}">LANGUAGES — BY BYTES, ACROSS PUBLIC REPOS</text>')
    x = 40
    for i, (name, v) in enumerate(top_langs):
        w = 920 * v / tot
        b.append(f'<rect x="{x:.1f}" y="{ly}" width="{max(w-2,1):.1f}" height="16" fill="{SHADES[i % len(SHADES)]}" class="draw" style="animation-delay:{.6+i*.08:.2f}s"/>')
        x += w
    x = 40
    for i, (name, v) in enumerate(top_langs):
        txt = f"{name} {100*v/tot:.1f}%"
        b.append(f'<rect x="{x}" y="{ly+34}" width="9" height="9" fill="{SHADES[i % len(SHADES)]}"/>')
        b.append(f'<text x="{x+15}" y="{ly+43}" class="mono" font-size="11.5" fill="{INK}">{esc(txt)}</text>')
        x += 15 + len(txt) * 7.0 + 26
    b.append(f'<text x="960" y="{H-22}" text-anchor="end" class="mono" font-size="10" letter-spacing="2" fill="{MUTE}">@{esc(login.upper())}  ·  UPDATED {dt.date.today().isoformat()}</text>')

    css = ENTRANCE_CSS + (".grow{transform-box:fill-box;transform-origin:bottom;animation:grow .9s cubic-bezier(.2,.8,.1,1) both}"
                          "@keyframes grow{from{transform:scaleY(0)}to{transform:scaleY(1)}}")
    return svg(W, H, "".join(b), css)


def _smooth(pts, floor=None):
    """Catmull-Rom through the points, as cubic Béziers."""
    d = f"M{pts[0][0]:.1f} {pts[0][1]:.1f}"
    for i in range(len(pts) - 1):
        p0 = pts[max(i - 1, 0)]; p1 = pts[i]; p2 = pts[i + 1]; p3 = pts[min(i + 2, len(pts) - 1)]
        c1 = (p1[0] + (p2[0] - p0[0]) / 6, p1[1] + (p2[1] - p0[1]) / 6)
        c2 = (p2[0] - (p3[0] - p1[0]) / 6, p2[1] - (p3[1] - p1[1]) / 6)
        if floor is not None:  # never overshoot below the month's baseline
            c1, c2 = (c1[0], min(c1[1], floor)), (c2[0], min(c2[1], floor))
        d += f" C{c1[0]:.1f} {c1[1]:.1f} {c2[0]:.1f} {c2[1]:.1f} {p2[0]:.1f} {p2[1]:.1f}"
    return d


def seismograph(days):
    """Twelve months as stacked ridgelines: one line per month, one sample per day."""
    W, H = 1000, 710
    months = {}
    for d, c in days:
        dd = dt.date.fromisoformat(d)
        months.setdefault((dd.year, dd.month), {})[dd.day] = c
    keys = sorted(months)[-12:]
    mx = max([c for k in keys for c in months[k].values()] + [1])
    x0, x1 = 150, 940
    top, gap, amp = 200, 34, 96
    b = [f'<rect width="{W}" height="{H}" fill="{PAPER}"/>', grid(W, H)]
    b.append(label(40, 48, "05", "SEISMOGRAPH"))
    b.append(f'<text x="960" y="48" text-anchor="end" class="mono" font-size="11" letter-spacing="2" fill="{MUTE}">ONE LINE PER MONTH  ·  ONE SAMPLE PER DAY</text>')
    b.append(f'<rect x="40" y="64" width="920" height="1.5" fill="{INK}" class="draw"/>')

    # peak
    pk, pday, pval = None, None, 0
    for k in keys:
        for day, c in months[k].items():
            if c > pval:
                pk, pday, pval = k, day, c

    step = (x1 - x0) / 30
    for i, k in enumerate(keys):
        base = top + i * gap
        vals = months[k]
        pts = [(x0 - 60, base), (x0 - 20, base)]
        for day in range(1, 32):
            c = vals.get(day, 0)
            pts.append((x0 + (day - 1) * step, base - amp * (c / mx) ** 0.5))
        pts += [(x1 + 20, base), (x1 + 50, base)]
        path = _smooth(pts, base)
        hot = (k == pk)
        delay = .25 + i * .11
        b.append(f'<path d="{path} L{x1+50} {base+40} L{x0-60} {base+40} Z" fill="{PAPER}" class="fade" style="animation-delay:{delay:.2f}s"/>')
        b.append(f'<path d="{path}" fill="none" stroke="{SIGNAL if hot else INK}" stroke-width="{2.2 if hot else 1.5}" stroke-linejoin="round" pathLength="1" class="pen" style="animation-delay:{delay:.2f}s"/>')
        name = dt.date(k[0], k[1], 1).strftime("%b %y").upper()
        b.append(f'<text x="40" y="{base+4}" class="mono fade" font-size="10.5" letter-spacing="2" fill="{SIGNAL if hot else MUTE}" style="animation-delay:{delay:.2f}s">{name}</text>')

    # callout on the peak
    if pk:
        i = keys.index(pk)
        base = top + i * gap
        px = x0 + (pday - 1) * step
        py = base - amp
        tx = px + 46 if px < 760 else px - 46
        anchor = "start" if px < 760 else "end"
        lw = len(f"PEAK — {pval} ON {dt.date(pk[0], pk[1], pday).strftime('%b %d').upper()}") * 8.4
        ly = max(py - 34, 100)
        b.append(f'<g class="fade" style="animation-delay:{.25 + len(keys)*.11 + .6:.2f}s">'
                 f'<circle cx="{px:.1f}" cy="{py:.1f}" r="4.5" fill="{SIGNAL}"/>'
                 f'<line x1="{px:.1f}" y1="{py:.1f}" x2="{tx:.1f}" y2="{ly:.1f}" stroke="{SIGNAL}" stroke-width="1.2"/>'
                 f'<rect x="{(tx + 2) if anchor=="start" else (tx - 10 - lw):.1f}" y="{ly-11:.1f}" width="{lw + 8:.1f}" height="21" fill="{PAPER}" stroke="{SIGNAL}" stroke-width="1"/>'
                 f'<text x="{tx + (6 if anchor=="start" else -6):.1f}" y="{ly+4:.1f}" text-anchor="{anchor}" class="mono" font-size="10.5" letter-spacing="2" fill="{SIGNAL}">PEAK — {pval} ON {dt.date(pk[0], pk[1], pday).strftime("%b %d").upper()}</text></g>')

    # day ruler
    ry = top + (len(keys) - 1) * gap + 34
    b.append(f'<rect x="{x0}" y="{ry}" width="{x1-x0}" height="1" fill="{RULE}"/>')
    for day in (1, 8, 15, 22, 29):
        x = x0 + (day - 1) * step
        b.append(f'<rect x="{x:.1f}" y="{ry}" width="1" height="6" fill="{MUTE}"/>'
                 f'<text x="{x:.1f}" y="{ry+20}" text-anchor="middle" class="mono" font-size="10" letter-spacing="1" fill="{MUTE}">{day:02d}</text>')

    # recording head, sweeping forever
    b.append(f'<g class="head"><rect x="{x0}" y="{top-amp-6}" width="1.5" height="{ry-top+amp+6}" fill="{SIGNAL}" opacity=".85"/>'
             f'<path d="M{x0-5} {top-amp-14} L{x0+6.5} {top-amp-14} L{x0+.75} {top-amp-5} Z" fill="{SIGNAL}"/></g>')
    b.append(f'<text x="40" y="{H-28}" class="serif" font-size="22" fill="{INK}">Fig. 02 — a year of commits, recorded like ground motion.</text>')
    b.append(f'<text x="960" y="{H-30}" text-anchor="end" class="mono" font-size="10" letter-spacing="2" fill="{MUTE}">AMPLITUDE = SQRT(DAILY CONTRIBUTIONS)</text>')
    css = ENTRANCE_CSS + (
        f".pen{{stroke-dasharray:1;stroke-dashoffset:1;animation:pen 1.6s cubic-bezier(.5,0,.2,1) both}}@keyframes pen{{to{{stroke-dashoffset:0}}}}"
        f".head{{animation:head 7s cubic-bezier(.45,0,.55,1) 2.2s infinite both}}@keyframes head{{0%{{transform:translateX(0);opacity:0}}6%{{opacity:1}}94%{{opacity:1}}100%{{transform:translateX({x1-x0}px);opacity:0}}}}")
    return svg(W, H, "".join(b), css)


def main():
    login = sys.argv[1] if len(sys.argv) > 1 else "Vortex-Xx"
    total, days, langs = fake() if "--fake" in sys.argv else fetch(login)
    for theme in THEMES:
        use_theme(theme)
        build_static()
        save("pulse.svg", render(login, total, days, langs))
        save("seismo.svg", seismograph(days))
    print(f"pulse: {total} contributions, {len(langs)} languages")


if __name__ == "__main__":
    main()
