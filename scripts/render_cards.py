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
     "Modern social
