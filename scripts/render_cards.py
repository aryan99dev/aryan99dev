#!/usr/bin/env python3
"""Render self-contained animated SVG cards for aryan99dev's GitHub profile README.

Design system: High-contrast Manga Ink Noir aesthetic matching the avatar portrait
──────────────────────────────────────────────────────────────────────────────────
- Tactile crisp white paper cards (#ffffff) with large rounded corners (rx="28")
- Editorial typography: Instrument Serif (huge Roman name + Italic surname, size 78px)
- Clean modern sans-serif for descriptions and bio
- Monospace for tags, links, and metadata
- Embedded high-resolution anime ink portrait on the right of the Hero card
- Three monochromatic noir tiles:
  - BUILD: Pitch Black (#09090b) -> "4 projects" (white text)
  - BRAND: Deep Charcoal (#18181b) -> "10+ repos" (white text)
  - LEARN: Stark White (#ffffff) -> "BCA '26" (black ink text)
- Contributions chart in clean paper aesthetic with solid black bars (#09090b)
- GitHub contribution graph in 5-level monochrome ink scale (#f4f4f5 to #09090b)
- CSS keyframes (rise, fade) + SMIL (bar grow, opacity stagger)
- prefers-reduced-motion: disables all animations, static frame rendered
- STATIC=1: frozen final frame, outputs to cards-static/ + preview.html
"""
from __future__ import annotations

import argparse
import base64
import calendar
import datetime as dt
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import textwrap
import urllib.request
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

# ═══════════════════════════════════════════════════════════════════ CONFIG

ROOT   = Path(__file__).resolve().parents[1]
STATIC = os.getenv("STATIC", "0") == "1"
OUT    = ROOT / ("cards-static" if STATIC else "cards")
DATA_FILE       = ROOT / "contribution-data.json"
ASSETS_DIR      = ROOT / "assets"
AVATAR_PATH     = ASSETS_DIR / "avatar.png"

# ── identity ──────────────────────────────────────────────────────────────────
USERNAME = "aryan99dev"
FIRST_NAME = "Aryan"
LAST_NAME  = "Sharma"
ROLE_TAG   = "FULLSTACK DEVELOPER · BCA STUDENT"
BIO_L1     = "I build modern web apps, learn new technologies,"
BIO_L2     = "and create useful digital experiences."
WEBSITE    = f"github.com/{USERNAME}"
EMAIL      = "aryan99dev00@gmail.com"

# ── palette (Manga Ink Noir: Black, Charcoal, Slate, White) ───────────────────
CARD_BG   = "#ffffff"     # crisp white paper canvas
CARD_STR  = "#e4e4e7"     # subtle slate border
TEXT_PRI  = "#09090b"     # rich pitch black
TEXT_SEC  = "#3f3f46"     # body text charcoal
TEXT_MUT  = "#71717a"     # metadata / tag grey
TEXT_SUB  = "#a1a1aa"     # subtle grey

# Tile colours (monochrome gradient: Black -> Charcoal -> White)
BLACK_TILE = "#09090b"    # BUILD tile
DARK_TILE  = "#18181b"    # BRAND tile
WHITE_TILE = "#ffffff"    # LEARN tile

# Contribution graph 5 levels (clean monochrome ink scale)
GRAPH_EMPTY = "#f4f4f5"   # level 0 (empty paper)
GRAPH_LVL1  = "#d4d4d8"   # level 1 (pencil sketch grey)
GRAPH_LVL2  = "#71717a"   # level 2 (medium ink)
GRAPH_LVL3  = "#27272a"   # level 3 (dark charcoal)
GRAPH_LVL4  = "#09090b"   # level 4 (pitch black peak)
GRAPH_LEVELS = [GRAPH_EMPTY, GRAPH_LVL1, GRAPH_LVL2, GRAPH_LVL3, GRAPH_LVL4]

# ── featured repos ────────────────────────────────────────────────────────────
FEATURED = [
    ("Portfolio",
     "Personal site built with Next.js and React, featuring modern UI and responsive layouts.",
     "Next.js · React · TypeScript",
     f"https://github.com/{USERNAME}/Portfolio",
     "#09090b"),
    ("Prism",
     "Modern social platform: authentication, profiles, real-time posts, and interactive UI.",
     "React · TypeScript · Vite · Tailwind · Appwrite",
     f"https://github.com/{USERNAME}/Prism",
     "#18181b"),
    ("Movie-App",
     "Movie discovery application with search, detailed view, and responsive media grid.",
     "React · Vite · Tailwind CSS",
     f"https://github.com/{USERNAME}/Movie-App",
     "#27272a"),
    ("CodeLens AI",
     "AI-powered codebase analyzer and code review tool packaged as a standalone Windows .exe.",
     "TypeScript · Node.js · Bun · GitHub Actions",
     f"https://github.com/{USERNAME}/codelens-ai",
     "#3f3f46"),
]

# ── 3 tiles in a row (BUILD, BRAND/EXPLORE, LEARN/CONNECT) ───────────────────
TILES = [
    ("tile-build.svg",
     "BUILD", "4", "projects",
     "Portfolio, Prism, Movie-App & CodeLens AI.",
     "Built with Next.js, React & TypeScript.",
     f"https://github.com/{USERNAME}/Portfolio",
     "Build — 4 featured projects",
     BLACK_TILE, "#ffffff", "#ffffff", BLACK_TILE),
    ("tile-explore.svg",
     "BRAND", "10+", "repos",
     "Open source contributions and experiments.",
     "Active development, animations & UI.",
     f"https://github.com/{USERNAME}?tab=repositories",
     "Brand — all repositories",
     DARK_TILE, "#ffffff", "#ffffff", DARK_TILE),
    ("tile-connect.svg",
     "LEARN", "BCA", "'26",
     "Shoolini University, India.",
     "Exploring web architecture & full-stack.",
     f"mailto:{EMAIL}",
     "Learn — BCA student at Shoolini",
     WHITE_TILE, "#09090b", "#27272a", "#e4e4e7"),
]

# ── fonts ─────────────────────────────────────────────────────────────────────
FONTS = {
    "Instrument Serif": ("Instrument+Serif:ital@0;1", [400]),
}
UNICODES  = "U+0020-007E,U+00B7,U+00B0,U+2014,U+2019,U+2192,U+2197,U+25A0,U+25CF"
CHROME_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
FONT_CSS  = ""

# ═══════════════════════════════════════════════════════════════════ DATA

def refresh_contributions() -> None:
    token = os.getenv("GH_TOKEN") or os.getenv("GITHUB_TOKEN")
    if not token:
        print("::warning::No GH_TOKEN — keeping existing data.", file=sys.stderr)
        return
    end   = dt.datetime.now(dt.timezone.utc).replace(microsecond=0)
    start = end - dt.timedelta(days=365)
    query = textwrap.dedent("""\
        query($login:String!,$from:DateTime!,$to:DateTime!){
          user(login:$login){
            contributionsCollection(from:$from,to:$to){
              contributionCalendar{
                totalContributions
                weeks{contributionDays{date contributionCount}}
              }
            }
          }
        }""")
    body = json.dumps({
        "query": query,
        "variables": {"login": USERNAME, "from": start.isoformat(), "to": end.isoformat()},
    }).encode()
    req = urllib.request.Request(
        "https://api.github.com/graphql", data=body, method="POST",
        headers={"Authorization": f"Bearer {token}",
                 "Content-Type": "application/json",
                 "User-Agent": USERNAME},
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as resp:
            result = json.loads(resp.read().decode())
        cal  = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        days = [d for week in cal["weeks"] for d in week["contributionDays"]]
    except Exception as exc:
        print(f"::warning::Contribution refresh failed ({exc}).", file=sys.stderr)
        return
    old = _load_json()
    if old.get("days") == days:
        print("Contribution data unchanged.")
        return
    DATA_FILE.write_text(
        json.dumps({"username": USERNAME, "updated_at": end.isoformat(),
                    "total_contributions": cal["totalContributions"], "days": days},
                   indent=2) + "\n", encoding="utf-8")
    print(f"Updated {DATA_FILE.name}: {len(days)} days, {cal['totalContributions']} contributions.")


def _load_json() -> dict:
    try:
        d = json.loads(DATA_FILE.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def clean_days(raw) -> list[tuple[dt.date, int]]:
    out = []
    for item in (raw if isinstance(raw, list) else []):
        try:
            out.append((dt.date.fromisoformat(item["date"]),
                        max(0, int(item["contributionCount"]))))
        except (KeyError, ValueError, TypeError):
            continue
    return sorted(out)


def _month_shift(d: dt.date, delta: int) -> tuple[int, int]:
    idx = d.year * 12 + d.month - 1 + delta
    return idx // 12, idx % 12 + 1


def contribution_stats(days: list[tuple[dt.date, int]],
                       today: dt.date | None = None) -> dict:
    today = today or dt.datetime.now(dt.timezone.utc).date()
    months_keys = [_month_shift(today, -i) for i in range(11, -1, -1)]
    start       = dt.date(*months_keys[0], 1)
    window      = [(d, c) for d, c in days if start <= d <= today]
    per_month    = Counter()
    weekday_sum  = Counter()
    weekday_days = Counter()
    for d, c in window:
        per_month[(d.year, d.month)] += c
        if c:
            n = calendar.day_name[d.weekday()]
            weekday_sum[n] += c; weekday_days[n] += 1
    active = {d for d, c in window if c}
    cursor = today if today in active else today - dt.timedelta(days=1)
    streak = 0
    while cursor in active:
        streak += 1; cursor -= dt.timedelta(days=1)
    months  = [(calendar.month_abbr[m], per_month.get((y, m), 0)) for y, m in months_keys]
    busiest = (max(weekday_sum, key=lambda k: (weekday_sum[k], weekday_days[k]))
               if weekday_sum else "None yet")
    return {"months": months, "streak": streak, "active_days": len(active),
            "busiest": busiest, "total": sum(c for _, c in window),
            "max_month": max(v for _, v in months) or 1,
            "range": (f"{calendar.month_abbr[months_keys[0][1]]} {months_keys[0][0]}"
                      f" – {calendar.month_abbr[months_keys[-1][1]]} {months_keys[-1][0]}")}

# ═══════════════════════════════════════════════════════════════════ FONTS

def subset_font(family: str) -> str:
    try:
        spec, _ = FONTS[family]
        req = urllib.request.Request(
            f"https://fonts.googleapis.com/css2?family={spec}&display=swap",
            headers={"User-Agent": CHROME_UA})
        css_data = urllib.request.urlopen(req, timeout=10).read().decode()
        urls = re.findall(r"url\((https://[^)]+)\)", css_data)
        if not urls:
            return ""
        data = urllib.request.urlopen(urls[0], timeout=10).read()
        b64 = base64.b64encode(data).decode()
        return (f"@font-face{{font-family:'{family}';font-weight:400;font-style:normal;"
                f"src:url(data:font/woff2;base64,{b64}) format('woff2');}}")
    except Exception:
        return ""

# ═══════════════════════════════════════════════════════════════════ AVATAR HELPER

def get_avatar_b64() -> str:
    """Load, optimize, and encode avatar image as base64 PNG."""
    if not AVATAR_PATH.exists():
        return ""
    try:
        from PIL import Image
        im = Image.open(AVATAR_PATH)
        # Resize to clean 450x450 for crisp display at 340x340
        im_opt = im.resize((450, 450), Image.Resampling.LANCZOS)
        buf = io.BytesIO()
        im_opt.save(buf, format="PNG", optimize=True)
        return base64.b64encode(buf.getvalue()).decode("utf-8")
    except Exception:
        return base64.b64encode(AVATAR_PATH.read_bytes()).decode("utf-8")

# ═══════════════════════════════════════════════════════════════════ SVG HELPERS

def _css_styles() -> str:
    anim = "" if STATIC else (
        "@keyframes enter{from{opacity:0;transform:translateY(16px)}to{opacity:1;transform:translateY(0)}}"
        "@keyframes grow{from{transform:scaleY(0)}to{transform:scaleY(1)}}"
        "@keyframes float{0%,100%{transform:translateY(0px)}50%{transform:translateY(-6px)}}"
        "@keyframes arrowShift{0%,100%{transform:translateX(0)}50%{transform:translateX(4px)}}"
        "@keyframes arrowDiag{0%,100%{transform:translate(0,0)}50%{transform:translate(3px,-3px)}}"
        "@keyframes pulseDot{0%,100%{opacity:1}50%{opacity:0.35}}"
        "@keyframes pop{from{opacity:0;transform:scale(0.92)}to{opacity:1;transform:scale(1)}}"
        "@keyframes blink{0%,49%{opacity:1}50%,100%{opacity:0}}"
        "@keyframes radar{0%{r:4.5px;opacity:0.85}100%{r:14px;opacity:0}}"
        "@keyframes scanner{0%{transform:translateX(0px);opacity:0}15%{opacity:0.35}85%{opacity:0.35}100%{transform:translateX(820px);opacity:0}}"
        "@keyframes lightBeamWide{0%{transform:translateX(0px)}35%,100%{transform:translateX(1510px)}}"
        "@keyframes lightBeamTile{0%{transform:translateX(0px)}35%,100%{transform:translateX(620px)}}"
        "@keyframes auraGlow{0%,100%{opacity:0.02;transform:scale(1)}50%{opacity:0.055;transform:scale(1.05)}}"
        "@keyframes peakBreathe{0%,100%{opacity:1}50%{opacity:0.65}}"
        ".enter{animation:enter .75s cubic-bezier(.16,1,.3,1) both}"
        ".bar{transform-box:fill-box;transform-origin:50% 100%;animation:grow .8s cubic-bezier(.16,1,.3,1) both}"
        ".avatar-float{transform-box:fill-box;transform-origin:50% 50%;animation:float 4.2s ease-in-out infinite}"
        ".arrow-shift{display:inline-block;animation:arrowShift 2.2s ease-in-out infinite}"
        ".arrow-diag{display:inline-block;animation:arrowDiag 2.2s ease-in-out infinite}"
        ".pulse{animation:pulseDot 2.4s ease-in-out infinite}"
        ".pill-pop{transform-box:fill-box;transform-origin:50% 50%;animation:pop .6s cubic-bezier(.16,1,.3,1) both}"
        ".cursor{animation:blink 0.8s step-end infinite}"
        ".aura{transform-box:fill-box;transform-origin:50% 50%;animation:auraGlow 4.2s ease-in-out infinite}"
        ".radar-ping{transform-box:fill-box;transform-origin:50% 50%;animation:radar 2.4s cubic-bezier(.16,1,.3,1) infinite}"
        ".beam-wide{animation:lightBeamWide 6.2s ease-in-out infinite}"
        ".beam-tile{animation:lightBeamTile 5.2s ease-in-out infinite}"
        ".scanner-line{animation:scanner 6s ease-in-out infinite}"
        ".peak-pulse{animation:peakBreathe 3s ease-in-out infinite}"
        "@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important} animate,animateTransform{display:none!important} .type-clip{width:100%!important}}"
    )
    return (
        f"<style>"
        f"{FONT_CSS}"
        f".serif{{font-family:'Instrument Serif',Georgia,serif;}}"
        f".sans{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif;}}"
        f".mono{{font-family:ui-monospace,'JetBrains Mono',SFMono-Regular,Menlo,Monaco,Consolas,monospace;}}"
        f"{anim}"
        f"</style>"
    )


def _svg_open(w: int, h: int, label: str, bg_color: str = CARD_BG, rx: int = 28, stroke_color: str = CARD_STR) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" '
        f'viewBox="0 0 {w} {h}" role="img" aria-label="{escape(label)}">\n'
        f'{_css_styles()}\n'
        f'<rect width="{w}" height="{h}" rx="{rx}" fill="{bg_color}" '
        f'stroke="{stroke_color}" stroke-width="1"/>\n'
    )


def _enter(delay: float) -> str:
    if STATIC:
        return "<g>"
    return f'<g class="enter" style="animation-delay:{delay:.2f}s">'


def _card_shine(w: int, h: int, rx: int, card_id: str, bg_color: str, delay: float = 0.0) -> str:
    if STATIC:
        return ""
    is_dark = (bg_color not in (WHITE_TILE, CARD_BG, "#ffffff", "white"))
    
    # Dark cards get a crisp silver-white ray; white cards get a subtle satin ink sweep
    if is_dark:
        stop_col = "#ffffff"
        mid_op = "0.14"
        edge_op = "0.03"
    else:
        stop_col = "#09090b"
        mid_op = "0.055"
        edge_op = "0.015"

    is_tile = (w <= 350)
    dur = 5.2 if is_tile else 6.2
    beam_cls = "beam-tile" if is_tile else "beam-wide"
    beam_w = 100 if is_tile else 190
    beam_h = h + 120
    x_start = -beam_w - 40
    travel = 620 if is_tile else 1510
    
    # SMIL translation: 35% time to glide across, 65% rest time offscreen
    smil = (
        f'<animateTransform attributeName="transform" type="translate" '
        f'values="0,0; {travel},0; {travel},0" keyTimes="0; 0.35; 1" '
        f'dur="{dur}s" begin="{delay:.1f}s" repeatCount="indefinite"/>'
    )
    
    return (
        f'<defs>\n'
        f'<clipPath id="{card_id}-clip"><rect width="{w}" height="{h}" rx="{rx}"/></clipPath>\n'
        f'<linearGradient id="{card_id}-shine" x1="0" y1="0" x2="1" y2="0">\n'
        f'<stop offset="0%" stop-color="{stop_col}" stop-opacity="0"/>\n'
        f'<stop offset="35%" stop-color="{stop_col}" stop-opacity="{edge_op}"/>\n'
        f'<stop offset="50%" stop-color="{stop_col}" stop-opacity="{mid_op}"/>\n'
        f'<stop offset="65%" stop-color="{stop_col}" stop-opacity="{edge_op}"/>\n'
        f'<stop offset="100%" stop-color="{stop_col}" stop-opacity="0"/>\n'
        f'</linearGradient>\n'
        f'</defs>\n'
        f'<g clip-path="url(#{card_id}-clip)">\n'
        f'<g class="{beam_cls}" style="animation-delay:{delay:.2f}s">\n'
        f'{smil}\n'
        f'<rect x="{x_start}" y="-40" width="{beam_w}" height="{beam_h}" fill="url(#{card_id}-shine)" transform="skewX(-22)"/>\n'
        f'</g>\n'
        f'</g>\n'
    )


def _save(name: str, svg: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(svg + "</svg>\n", encoding="utf-8")


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

# ═══════════════════════════════════════════════════════════════════ CARDS

# ── 1. Hero Card (Manga Ink Noir Aesthetic) ──────────────────────────────────

def hero_card() -> None:
    """
    920 × 380  Paper Card
    ─────────────────────
    Top Tag:    ■ FULLSTACK DEVELOPER · BCA STUDENT
    Name:       Aryan (Roman)
                Sharma (Italic) — 78px Instrument Serif
    Bio:        I build modern web apps, learn new technologies,
                and create useful digital experiences.
    Link:       github.com/aryan99dev ↗
    Right side: Embedded anime ink portrait (seamless white-on-white)
    """
    W, H = 920, 380
    avatar_b64 = get_avatar_b64()

    s = _svg_open(W, H, f"{FIRST_NAME} {LAST_NAME} — {ROLE_TAG}", bg_color=CARD_BG, rx=28)
    s += _card_shine(W, H, 28, "hero-shine", CARD_BG, delay=0.0)
    s += _enter(0.0)

    # 1. Top tag: black square with radar ripple beacon + all-caps tracking
    pulse_smil = "" if STATIC else '<animate attributeName="opacity" values="1;0.4;1" dur="2.4s" repeatCount="indefinite"/>'
    radar_smil = "" if STATIC else '<animate attributeName="r" values="4.5;13;4.5" dur="2.4s" repeatCount="indefinite"/><animate attributeName="opacity" values="0.8;0;0.8" dur="2.4s" repeatCount="indefinite"/>'
    s += (
        f'<circle cx="52.5" cy="48.5" r="4.5" fill="{TEXT_PRI}" class="pulse">{pulse_smil}</circle>\n'
        f'<circle cx="52.5" cy="48.5" r="4.5" fill="none" stroke="{TEXT_PRI}" stroke-width="1.2" opacity="0.8" class="radar-ping">{radar_smil}</circle>\n'
        f'<text x="68" y="52" class="mono" font-size="11" font-weight="600" '
        f'letter-spacing="2.5" fill="{TEXT_MUT}">{escape(ROLE_TAG)}</text>\n'
    )

    # 2. Huge editorial serif name (stacked) with staggered entrance
    s += (
        f'<text x="46" y="146" class="serif" font-size="78" fill="{TEXT_PRI}">{escape(FIRST_NAME)}</text>\n'
        f'<text x="46" y="218" class="serif" font-size="78" font-style="italic" fill="{TEXT_PRI}">{escape(LAST_NAME)}</text>\n'
    )

    # 3. Bio text with typewriter reveal + infinite blinking cursor block
    clip1_w = "420" if STATIC else "0"
    clip2_w = "325" if STATIC else "0"
    anim1 = "" if STATIC else '<animate attributeName="width" from="0" to="420" dur="1.1s" begin="0.3s" fill="freeze" calcMode="linear"/>'
    anim2 = "" if STATIC else '<animate attributeName="width" from="0" to="325" dur="0.9s" begin="1.4s" fill="freeze" calcMode="linear"/>'
    cur_anim = "" if STATIC else '<animate attributeName="opacity" values="1;0;1" dur="0.8s" begin="1.4s" repeatCount="indefinite"/>'

    s += (
        f'<defs>\n'
        f'<clipPath id="bio-clip-1"><rect class="type-clip" x="48" y="255" width="{clip1_w}" height="24">{anim1}</rect></clipPath>\n'
        f'<clipPath id="bio-clip-2"><rect class="type-clip" x="48" y="280" width="{clip2_w}" height="24">{anim2}</rect></clipPath>\n'
        f'</defs>\n'
        f'<g clip-path="url(#bio-clip-1)"><text x="48" y="272" class="sans" font-size="15.5" fill="{TEXT_SEC}">{escape(BIO_L1)}</text></g>\n'
        f'<g clip-path="url(#bio-clip-2)"><text x="48" y="296" class="sans" font-size="15.5" fill="{TEXT_SEC}">{escape(BIO_L2)}</text></g>\n'
        f'<rect x="375" y="284" width="7" height="15" rx="1" fill="{TEXT_PRI}" class="cursor">{cur_anim}</rect>\n'
    )

    # 4. Link at bottom with animated arrow nudge
    arrow_smil = "" if STATIC else '<animateTransform attributeName="transform" type="translate" values="0,0; 3,-3; 0,0" dur="2.2s" repeatCount="indefinite"/>'
    s += (
        f'<text x="48" y="340" class="mono" font-size="13.5" fill="{TEXT_PRI}">{escape(WEBSITE)}</text>\n'
        f'<g class="arrow-diag">{arrow_smil}'
        f'<text x="238" y="340" class="sans" font-size="14" font-weight="bold" fill="{TEXT_PRI}">↗</text>'
        f'</g>\n'
    )

    s += "</g>\n"

    # 5. Right side: Embedded high-resolution anime portrait with breathing float and ambient aura
    if avatar_b64:
        img_w, img_h = 330, 330
        img_x = W - img_w - 35
        img_y = (H - img_h) // 2
        float_smil = "" if STATIC else '<animateTransform attributeName="transform" type="translate" values="0,0; 0,-6; 0,0" dur="4.5s" repeatCount="indefinite"/>'
        aura_smil = "" if STATIC else '<animate attributeName="r" values="165;176;165" dur="4.5s" repeatCount="indefinite"/><animate attributeName="opacity" values="0.02;0.05;0.02" dur="4.5s" repeatCount="indefinite"/>'

        s += _enter(0.2)
        s += (
            f'<defs>\n'
            f'<filter id="hero-blur" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="18"/></filter>\n'
            f'<clipPath id="hero-img-clip"><rect x="{img_x}" y="{img_y}" width="{img_w}" height="{img_h}" rx="24"/></clipPath>\n'
            f'</defs>\n'
            f'<circle class="aura" cx="{img_x + img_w/2:.1f}" cy="{img_y + img_h/2:.1f}" r="168" fill="{TEXT_PRI}" opacity="0.02" filter="url(#hero-blur)">{aura_smil}</circle>\n'
            f'<g class="avatar-float">{float_smil}'
            f'<image href="data:image/png;base64,{avatar_b64}" '
            f'x="{img_x}" y="{img_y}" width="{img_w}" height="{img_h}" '
            f'preserveAspectRatio="xMidYMid meet" clip-path="url(#hero-img-clip)"/>'
            f'</g>\n'
            f'</g>\n'
        )

    _save("hero.svg", s)


# ── 2. Three Tiles (Monochrome Noir Gradient) ────────────────────────────────

def tile_card(i: int, tile: tuple) -> None:
    """
    300 × 330  Solid Monochrome Tile
    ─────────────────────────────────
    Tile 1: Jet Black (#09090b) -> BUILD (4 projects)
    Tile 2: Deep Charcoal (#18181b) -> BRAND (10+ repos)
    Tile 3: Stark White (#ffffff) -> LEARN (BCA '26)
    """
    file, label, val_num, val_word, desc1, desc2, _href, _alt, bg_col, text_col, sub_col, stroke_col = tile
    W, H = 300, 330

    s = _svg_open(W, H, f"{label} tile", bg_color=bg_col, rx=26, stroke_color=stroke_col)
    s += _card_shine(W, H, 26, f"tile-{i}-shine", bg_col, delay=0.6 + i * 0.5)
    s += _enter(0.25 + i * 0.12)

    # Top row: all-caps label + animated arrow
    arrow_smil = "" if STATIC else '<animateTransform attributeName="transform" type="translate" values="0,0; 4,0; 0,0" dur="2.2s" repeatCount="indefinite"/>'
    s += (
        f'<text x="28" y="44" class="mono" font-size="12" font-weight="600" '
        f'letter-spacing="2" fill="{text_col}" opacity="0.95">{escape(label)}</text>\n'
        f'<g class="arrow-shift">{arrow_smil}'
        f'<text x="{W-28}" y="44" class="sans" font-size="18" font-weight="bold" '
        f'text-anchor="end" fill="{text_col}">→</text>'
        f'</g>\n'
    )

    # Big Instrument Serif Metric
    s += (
        f'<text x="26" y="156" class="serif" font-size="48" fill="{text_col}">'
        f'{escape(val_num)} <tspan font-style="italic">{escape(val_word)}</tspan>'
        f'</text>\n'
    )

    # Description lines
    s += (
        f'<text x="28" y="214" class="sans" font-size="14" fill="{sub_col}" opacity="0.95">'
        f'{escape(desc1)}</text>\n'
        f'<text x="28" y="238" class="sans" font-size="14" fill="{sub_col}" opacity="0.95">'
        f'{escape(desc2)}</text>\n'
    )

    s += "</g>\n"
    _save(file, s)


# ── 3. Contributions Activity Card ───────────────────────────────────────────

def contribution_card(st: dict) -> None:
    """
    920 × 320  Paper Card
    ─────────────────────
    Top Tag:    ■ CONTRIBUTION PULSE
    Title:      Activity Dashboard (Instrument Serif 38px)
    Subtitle:   Real GitHub activity across the last 12 calendar months (Typewriter)
    Pills:      Day Streak, Active Days, Busiest Day in slate noir tones
    Bars:       Solid pitch black (#09090b) with rounded top corners + peak crown shimmer
    """
    W, H = 920, 320
    s = _svg_open(W, H, "Contribution analytics", bg_color=CARD_BG, rx=28)
    s += _card_shine(W, H, 28, "contrib-shine", CARD_BG, delay=2.3)
    s += _enter(0.65)

    # 1. Top tag with live pulse and radar ripple
    pulse_smil = "" if STATIC else '<animate attributeName="opacity" values="1;0.4;1" dur="2.4s" repeatCount="indefinite"/>'
    radar_smil = "" if STATIC else '<animate attributeName="r" values="4;12;4" dur="2.4s" repeatCount="indefinite"/><animate attributeName="opacity" values="0.8;0;0.8" dur="2.4s" repeatCount="indefinite"/>'
    s += (
        f'<circle cx="52" cy="42" r="4" fill="{TEXT_PRI}" class="pulse">{pulse_smil}</circle>\n'
        f'<circle cx="52" cy="42" r="4" fill="none" stroke="{TEXT_PRI}" stroke-width="1.2" opacity="0.8" class="radar-ping">{radar_smil}</circle>\n'
        f'<text x="66" y="46" class="mono" font-size="11" font-weight="600" '
        f'letter-spacing="2" fill="{TEXT_MUT}">CONTRIBUTION PULSE</text>\n'
    )

    # 2. Title & Subtitle with typewriter reveal
    sub_text = "Real GitHub activity across the last 12 calendar months"
    sub_w = "480" if STATIC else "0"
    sub_anim = "" if STATIC else '<animate attributeName="width" from="0" to="480" dur="1.3s" begin="0.75s" fill="freeze" calcMode="linear"/>'
    sub_cur = "" if STATIC else '<animate attributeName="opacity" values="1;0;1" dur="0.8s" begin="0.75s" repeatCount="indefinite"/>'

    s += (
        f'<text x="46" y="86" class="serif" font-size="36" fill="{TEXT_PRI}">'
        f'Activity <tspan font-style="italic">Dashboard</tspan></text>\n'
        f'<defs>\n'
        f'<clipPath id="sub-clip"><rect class="type-clip" x="48" y="96" width="{sub_w}" height="20">{sub_anim}</rect></clipPath>\n'
        f'</defs>\n'
        f'<g clip-path="url(#sub-clip)"><text x="48" y="108" class="sans" font-size="13" fill="{TEXT_SEC}">{escape(sub_text)}</text></g>\n'
        f'<rect x="442" y="98" width="6" height="12" rx="1" fill="{TEXT_MUT}" class="cursor">{sub_cur}</rect>\n'
    )

    # 3. Stat pills on top-right with staggered pop entrance
    badges = [
        (str(st["streak"]),      "DAY STREAK",      "#f4f4f5", "#09090b"),
        (str(st["active_days"]), "ACTIVE DAYS",      "#09090b", "#ffffff"),
        (st["busiest"],          "BUSIEST",          "#f4f4f5", "#09090b"),
    ]
    for j, (val, lab, pill_bg, pill_fg) in enumerate(badges):
        bx = 520 + j * 126
        pill_delay = f' style="animation-delay:{0.75 + j * 0.12:.2f}s"' if not STATIC else ""
        s += (
            f'<g class="pill-pop"{pill_delay}>'
            f'<rect x="{bx}" y="44" width="118" height="52" rx="14" fill="{pill_bg}"/>\n'
            f'<text x="{bx+16}" y="67" class="sans" font-size="18" font-weight="bold" fill="{pill_fg}">'
            f'{escape(val)}</text>\n'
            f'<text x="{bx+16}" y="84" class="mono" font-size="9" font-weight="600" letter-spacing="1" fill="{pill_fg}">'
            f'{lab}</text>\n'
            f'</g>'
        )

    # 4. Bar chart
    cx, cy, cw, ch, gap = 48, 142, 824, 126, 12
    months = st["months"]
    bw     = (cw - gap * (len(months) - 1)) / len(months)
    max_month_val = st["max_month"]

    # baseline
    s += f'<line x1="{cx}" y1="{cy+ch}" x2="{cx+cw}" y2="{cy+ch}" stroke="{CARD_STR}" stroke-width="1"/>\n'

    for k, (m, v) in enumerate(months):
        bar_h = max(4.0, ch * v / max_month_val) if v else 4.0
        bx    = cx + k * (bw + gap)
        by    = cy + ch - bar_h
        fill  = TEXT_PRI if v else GRAPH_EMPTY
        is_peak = (v == max_month_val and v > 0)

        # Static bar
        s += f'<rect x="{bx:.1f}" y="{by:.1f}" width="{bw:.1f}" height="{bar_h:.1f}" rx="6" fill="{fill}"/>\n'

        if not STATIC and v:
            begin = f"{0.85 + k * 0.05:.2f}s"
            peak_anim = ""
            if is_peak:
                # Infinite subtle crown pulse on the highest month
                peak_anim = f'<animate attributeName="opacity" values="1;0.65;1" dur="2.8s" begin="{0.85 + k * 0.05 + 0.7:.2f}s" repeatCount="indefinite"/>'
            s += (
                f'<rect class="bar{" peak-pulse" if is_peak else ""}" x="{bx:.1f}" y="{cy+ch}" width="{bw:.1f}" height="0" rx="6" fill="{fill}">\n'
                f'<animate attributeName="height" from="0" to="{bar_h:.1f}" dur=".65s" begin="{begin}" fill="freeze"/>\n'
                f'<animate attributeName="y" from="{cy+ch}" to="{by:.1f}" dur=".65s" begin="{begin}" fill="freeze"/>\n'
                f'{peak_anim}'
                f'</rect>\n'
            )

        # Count above bar (fades in smoothly as bar lands)
        if v:
            count_smil = "" if STATIC else f'<animate attributeName="opacity" from="0" to="1" dur=".25s" begin="{0.85 + k * 0.05 + 0.45:.2f}s" fill="freeze"/>'
            count_opacity = ' opacity="0"' if not STATIC else ''
            s += (
                f'<text x="{bx+bw/2:.1f}" y="{by-6:.1f}" text-anchor="middle" '
                f'class="sans"{count_opacity} font-size="11" font-weight="600" fill="{TEXT_PRI}">{v}{count_smil}</text>\n'
            )
        # Month label below
        s += (
            f'<text x="{bx+bw/2:.1f}" y="{cy+ch+18}" text-anchor="middle" '
            f'class="mono" font-size="11" fill="{TEXT_MUT}">{m}</text>\n'
        )

    # Summary note
    note = (
        f'{st["total"]} contributions in the last 12 months  ·  {st["range"]}'
        if st["total"] else "No contribution data yet."
    )
    s += f'<text x="48" y="{H-16}" class="mono" font-size="11" fill="{TEXT_MUT}">{escape(note)}</text>\n'
    s += "</g>\n"
    _save("contributions.svg", s)


# ── 4. Featured Repo Cards ───────────────────────────────────────────────────

def repo_card(i: int, repo: tuple) -> None:
    """
    920 × 165  Paper Card
    ─────────────────────
    Tag:         ■ FEATURED REPOSITORY / 01
    Title:       Portfolio (Instrument Serif 38px)
    Description: Personal site built with Next.js...
    Stack pill:  Next.js · React · TypeScript
    Arrow:       → top-right
    """
    name, desc, stack, _url, accent = repo
    W, H = 920, 165

    s = _svg_open(W, H, f"{name} — featured repository", bg_color=CARD_BG, rx=24)
    s += _card_shine(W, H, 24, f"repo-{i}-shine", CARD_BG, delay=3.0 + (i - 1) * 0.5)
    s += _enter(1.3 + i * 0.18)

    # Tag with live pulse
    pulse_smil = "" if STATIC else '<animate attributeName="opacity" values="1;0.4;1" dur="2.4s" repeatCount="indefinite"/>'
    s += (
        f'<rect x="44" y="32" width="7" height="7" rx="1.5" fill="{accent}" class="pulse">{pulse_smil}</rect>\n'
        f'<text x="60" y="39" class="mono" font-size="10.5" font-weight="600" '
        f'letter-spacing="2" fill="{TEXT_MUT}">FEATURED REPOSITORY / 0{i}</text>\n'
    )

    # Title in Instrument Serif
    s += (
        f'<text x="42" y="80" class="serif" font-size="38" fill="{TEXT_PRI}">'
        f'{escape(name)}</text>\n'
    )

    # Description in sans-serif
    s += (
        f'<text x="44" y="108" class="sans" font-size="14" fill="{TEXT_SEC}">'
        f'{escape(desc)}</text>\n'
    )

    # Stack line
    s += (
        f'<text x="44" y="136" class="mono" font-size="11.5" font-weight="500" fill="{TEXT_PRI}">'
        f'{escape(stack)}</text>\n'
    )

    # Top right animated arrow
    arrow_smil = "" if STATIC else '<animateTransform attributeName="transform" type="translate" values="0,0; 4,0; 0,0" dur="2.2s" repeatCount="indefinite"/>'
    s += (
        f'<g class="arrow-shift">{arrow_smil}'
        f'<text x="{W-44}" y="60" class="sans" font-size="22" font-weight="bold" fill="{TEXT_PRI}">→</text>'
        f'</g>\n'
    )

    s += "</g>\n"
    _save(f"repo-{i}-{_slug(name)}.svg", s)


# ── 5. Contribution Graph (Heatmap) ──────────────────────────────────────────

def graph_card(days: list[tuple[dt.date, int]]) -> None:
    """
    920 × 240  Paper Card
    ─────────────────────
    Tag:      ■ CONSISTENCY MAP
    Title:    Activity Graph (Instrument Serif 32px)
    Subtitle: Daily contribution activity, last 52 weeks
    Grid:     52 columns of 7 clean rounded squares in monochrome ink scale
    """
    today  = dt.datetime.now(dt.timezone.utc).date()
    counts = dict(days)
    start  = today - dt.timedelta(weeks=52)
    start -= dt.timedelta(days=(start.weekday() + 1) % 7)
    total  = 53 * 7
    mx     = max([counts.get(start + dt.timedelta(days=k), 0) for k in range(total)] + [1])

    W, H = 920, 240
    s = _svg_open(W, H, "Contribution graph", bg_color=CARD_BG, rx=28)
    s += _card_shine(W, H, 28, "graph-shine", CARD_BG, delay=4.7)
    s += _enter(1.7)

    # Tag & Title with live pulse and radar ripple
    pulse_smil = "" if STATIC else '<animate attributeName="opacity" values="1;0.4;1" dur="2.4s" repeatCount="indefinite"/>'
    radar_smil = "" if STATIC else '<animate attributeName="r" values="3.5;11;3.5" dur="2.4s" repeatCount="indefinite"/><animate attributeName="opacity" values="0.8;0;0.8" dur="2.4s" repeatCount="indefinite"/>'
    s += (
        f'<circle cx="47.5" cy="35.5" r="3.5" fill="{TEXT_PRI}" class="pulse">{pulse_smil}</circle>\n'
        f'<circle cx="47.5" cy="35.5" r="3.5" fill="none" stroke="{TEXT_PRI}" stroke-width="1.2" opacity="0.8" class="radar-ping">{radar_smil}</circle>\n'
        f'<text x="60" y="39" class="mono" font-size="10.5" font-weight="600" '
        f'letter-spacing="2" fill="{TEXT_MUT}">CONSISTENCY MAP</text>\n'
        f'<text x="42" y="74" class="serif" font-size="32" fill="{TEXT_PRI}">'
        f'Activity <tspan font-style="italic">Graph</tspan></text>\n'
        f'<text x="44" y="94" class="sans" font-size="12.5" fill="{TEXT_SEC}">'
        f'Daily contribution activity — last 52 weeks</text>\n'
    )

    pitch, x0, y0 = 15.2, 44, 116
    last_month = None

    # Sonar scanning beam across the 52-week activity map
    if not STATIC:
        s += (
            f'<defs>\n'
            f'<linearGradient id="scan-beam" x1="0" y1="0" x2="0" y2="1">\n'
            f'<stop offset="0%" stop-color="{TEXT_PRI}" stop-opacity="0"/>\n'
            f'<stop offset="50%" stop-color="{TEXT_PRI}" stop-opacity="0.18"/>\n'
            f'<stop offset="100%" stop-color="{TEXT_PRI}" stop-opacity="0"/>\n'
            f'</linearGradient>\n'
            f'</defs>\n'
            f'<line class="scanner-line" x1="{x0}" y1="{y0-14}" x2="{x0}" y2="{y0+7*pitch+6}" stroke="url(#scan-beam)" stroke-width="2">\n'
            f'<animateTransform attributeName="transform" type="translate" values="0,0; 815,0; 0,0" dur="6.5s" repeatCount="indefinite"/>\n'
            f'</line>\n'
        )

    for k in range(total):
        d   = start + dt.timedelta(days=k)
        col, row = divmod(k, 7)

        # Month header
        if row == 0 and d.month != last_month and d <= today:
            last_month = d.month
            s += (
                f'<text x="{x0+col*pitch:.1f}" y="{y0-10}" class="mono" font-size="9" fill="{TEXT_MUT}">'
                f'{calendar.month_abbr[d.month].upper()}</text>\n'
            )

        if d > today:
            continue

        c   = counts.get(d, 0)
        lvl = 0 if c == 0 else min(4, 1 + int(3.999 * c / mx))
        col_color = GRAPH_LEVELS[lvl]
        cx2 = x0 + col * pitch
        cy2 = y0 + row * pitch

        s += (
            f'<rect x="{cx2:.1f}" y="{cy2:.1f}" width="12" height="12" rx="3" fill="{col_color}">'
            f'<title>{d.isoformat()}: {c} contribution{"s" if c!=1 else ""}</title>'
        )
        if not STATIC and c > 0:
            begin = f"{1.8 + col * 0.012:.3f}s"
            if lvl == 4:
                s += (
                    f'<animate attributeName="opacity" values="0;1" dur=".25s" begin="{begin}" fill="freeze"/>'
                    f'<animate attributeName="opacity" values="1;0.7;1" dur="3s" begin="{2.8 + col * 0.02:.2f}s" repeatCount="indefinite"/>'
                )
            else:
                s += f'<animate attributeName="opacity" values="0;1" dur=".25s" begin="{begin}" fill="freeze"/>'
        s += "</rect>\n"

    # Legend at bottom right
    leg_x = W - 180
    leg_y = H - 24
    s += f'<text x="{leg_x-36}" y="{leg_y+9}" class="mono" font-size="9" fill="{TEXT_MUT}">LESS</text>\n'
    for k, col in enumerate(GRAPH_LEVELS):
        s += f'<rect x="{leg_x + k * 16}" y="{leg_y}" width="11" height="11" rx="2.5" fill="{col}"/>\n'
    s += f'<text x="{leg_x + len(GRAPH_LEVELS) * 16 + 8}" y="{leg_y+9}" class="mono" font-size="9" fill="{TEXT_MUT}">MORE</text>\n'

    s += "</g>\n"
    _save("contribution-graph.svg", s)

# ═══════════════════════════════════════════════════════════════════ README

def _readme() -> str:
    tiles = "\n".join(
        f'<a href="{t[6]}"><img src="cards/{t[0]}" width="32.5%" alt="{escape(t[7])}" /></a>'
        for t in TILES
    )
    repos = "\n".join(
        f'<a href="{r[3]}"><img src="cards/repo-{i}-{_slug(r[0])}.svg" '
        f'width="100%" alt="{escape(r[0])} - {escape(r[2])}" /></a>'
        for i, r in enumerate(FEATURED, 1)
    )
    return (
        f'<div align="center">\n\n'
        f'<img src="cards/hero.svg" width="100%" alt="{escape(FIRST_NAME)} {escape(LAST_NAME)} - {escape(ROLE_TAG)}" />\n\n'
        f'{tiles}\n\n'
        f'<img src="cards/contributions.svg" width="100%" '
        f'alt="Monthly contributions, streak, active days and busiest weekday" />\n\n'
        f'</div>\n\n'
        f'## Selected work\n\n'
        f'{repos}\n\n'
        f'<div align="center">\n\n'
        f'<img src="cards/contribution-graph.svg" width="100%" '
        f'alt="Contribution graph - last 52 weeks" />\n\n'
        f'[GitHub](https://github.com/{USERNAME})'
        f' · [Portfolio](https://github.com/{USERNAME}/Portfolio)'
        f' · [Email](mailto:{EMAIL})\n\n'
        f'</div>\n\n'
        f'<!-- Cards generated by scripts/render_cards.py.'
        f' Edit FEATURED / TILES / palette there, never the SVGs. -->\n'
    )


def _preview_html(folder: str = "cards") -> str:
    names = (
        ["hero.svg"] + [t[0] for t in TILES] + ["contributions.svg"]
        + [f"repo-{i}-{_slug(r[0])}.svg" for i, r in enumerate(FEATURED, 1)]
        + ["contribution-graph.svg"]
    )
    imgs = "".join(f'<img src="{folder}/{n}" alt="{n}">' for n in names)
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<title>Aryan Sharma — Profile Cards Preview</title>'
        '<style>'
        'body{background:#09090b;margin:0;padding:24px;font-family:-apple-system,sans-serif;color:#e4e4e7}'
        '.toolbar{max-width:920px;margin:0 auto 20px;display:flex;justify-content:space-between;align-items:center;background:#18181b;padding:12px 20px;border-radius:14px;border:1px solid #27272a}'
        '.btn{background:#27272a;color:#fff;border:1px solid #3f3f46;padding:8px 16px;border-radius:8px;cursor:pointer;font-size:13px;font-weight:500;transition:all 0.2s}'
        '.btn:hover{background:#3f3f46}'
        '.btn.active{background:#fff;color:#000;border-color:#fff}'
        '.w{max-width:920px;margin:auto;display:flex;flex-wrap:wrap;gap:14px}'
        'img{width:100%;display:block;border-radius:28px}'
        'img[src*="tile-"]{width:calc(33.333% - 10px)}'
        '</style></head><body>'
        '<div class="toolbar">'
        f'<div><strong>Preview Mode:</strong> <span id="mode-label">{"Static Frame (cards-static/)" if STATIC else "Live Animated (cards/)"}</span></div>'
        '<div style="display:flex;gap:10px;">'
        '<button class="btn" onclick="replay()">↻ Replay Animations</button>'
        f'<button class="btn{" active" if not STATIC else ""}" id="btn-anim" onclick="setMode(\'cards\')">Live Animated</button>'
        f'<button class="btn{" active" if STATIC else ""}" id="btn-static" onclick="setMode(\'cards-static\')">Static Frame</button>'
        '</div></div>'
        f'<div class="w" id="container">{imgs}</div>'
        '<script>'
        'function setMode(dir){'
        'document.querySelectorAll("#container img").forEach(img=>{'
        'const name=img.src.split("/").pop().split("?")[0];'
        'img.src=dir+"/"+name+"?t="+Date.now();'
        '});'
        'document.getElementById("btn-anim").classList.toggle("active",dir==="cards");'
        'document.getElementById("btn-static").classList.toggle("active",dir==="cards-static");'
        'document.getElementById("mode-label").textContent=dir==="cards"?"Live Animated (cards/)":"Static Frame (cards-static/)";'
        '}'
        'function replay(){'
        'document.querySelectorAll("#container img").forEach(img=>{'
        'const src=img.src.split("?")[0];'
        'img.src=src+"?t="+Date.now();'
        '});'
        '}'
        '</script></body></html>'
    )

# ═══════════════════════════════════════════════════════════════════ MAIN

def main() -> None:
    global FONT_CSS
    ap = argparse.ArgumentParser(description="Render animated SVG cards for aryan99dev's README.")
    ap.add_argument("--refresh-contributions", action="store_true",
                    help="Fetch live data from GitHub GraphQL before rendering.")
    ap.add_argument("--skip-fonts", action="store_true",
                    help="Skip font subsetting (fast iteration, system fonts).")
    args = ap.parse_args()

    if args.refresh_contributions:
        refresh_contributions()

    if not args.skip_fonts:
        print("Subsetting fonts (Instrument Serif)…")
        FONT_CSS = "".join(subset_font(f) for f in FONTS)
    else:
        print("--skip-fonts: using system font fallbacks.")

    days  = clean_days(_load_json().get("days"))
    stats = contribution_stats(days)

    print("Rendering cards…")
    hero_card()
    for idx, tile in enumerate(TILES):
        tile_card(idx, tile)
    contribution_card(stats)
    for idx, repo in enumerate(FEATURED, 1):
        repo_card(idx, repo)
    graph_card(days)

    card_count = len(list(OUT.glob("*.svg")))

    if STATIC:
        (ROOT / "preview.html").write_text(_preview_html("cards-static"), encoding="utf-8")
        print(f"STATIC=1: {card_count} cards → {OUT.name}/   preview.html written (README untouched).")
    else:
        (ROOT / "README.md").write_text(_readme(), encoding="utf-8")
        (ROOT / "preview.html").write_text(_preview_html("cards"), encoding="utf-8")
        print(f"{card_count} cards → {OUT.name}/   README.md & preview.html updated.")

    embedded = sorted(set(re.findall(r"font-family:'([^']+)'", FONT_CSS)))
    print(f"Embedded fonts : {embedded or ['none — system fallback']}")
    print(f"Stats summary  : {json.dumps({k: v for k, v in stats.items() if k != 'months'})}")


if __name__ == "__main__":
    main()
