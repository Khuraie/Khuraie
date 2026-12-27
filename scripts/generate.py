#!/usr/bin/env python3
"""Generate dark & light profile SVGs for github.com/Khuraie using Python stdlib only."""

from __future__ import annotations

import datetime as dt
import json
import os
import subprocess
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
PORTRAIT_PATH = ASSETS / "portrait.json"
USERNAME = "Khuraie"

# Skip build/packaging/markup noise so the language bar reflects engineering code.
SKIP_LANGUAGES = {"Inno Setup", "Batchfile", "HTML", "CSS", "PowerShell", "Shell", "Makefile"}

WORDMARK = [
    r"    __ __  __                         _      ",
    r"   / //_/ / /_   __  __ _____ ____ _ (_) ___ ",
    r"  / ,<   / __ \ / / / // ___// __ `// / / _ \ ",
    r" / /| | / / / // /_/ // /   / /_/ // / /  __/",
    r"/_/ |_|/_/ /_/ \__,_//_/    \__,_//_/  \___/ ",
]

THEMES = {
    "dark": {
        "bg": "#090B10",
        "bay_bg": "#06080C",
        "border": "#262C36",
        "rule": "#1D222B",
        "accent": "#00A5FF",
        "accent_bright": "#56C8FF",
        "accent_soft": "#0C2233",
        "text": "#E6EDF3",
        "muted": "#8B949E",
        "dim": "#484F58",
        "wordmark": "#E6EDF3",
        "wordmark_slash": "#00A5FF",
        "swatches": ["#00A5FF", "#56C8FF", "#E6EDF3", "#6E7681", "#21262D"],
        "portrait": {
            "C2": "#56C8FF",
            "C1": "#00A5FF",
            "W": "#FFFFFF",
            "L": "#D0D7DE",
            "M": "#6E7681",
            "D": "#2A313C",
            "B": "#06080C",
        },
        "lang_other": "#484F58",
    },
    "light": {
        "bg": "#FFFFFF",
        "bay_bg": "#F6F8FA",
        "border": "#D0D7DE",
        "rule": "#E5EAF0",
        "accent": "#0088E8",
        "accent_bright": "#00A5FF",
        "accent_soft": "#E6F4FE",
        "text": "#1F2328",
        "muted": "#57606A",
        "dim": "#8C959F",
        "wordmark": "#1F2328",
        "wordmark_slash": "#0088E8",
        "swatches": ["#0088E8", "#38BDF8", "#1F2328", "#6E7781", "#D0D7DE"],
        "portrait": {
            "C2": "#0077D6",
            "C1": "#0098F0",
            "W": "#F6F8FA",
            "D": "#111827",
            "M": "#475569",
            "L": "#64748B",
            "B": "#F6F8FA",
        },
        "lang_other": "#94A3B8",
    },
}

FALLBACK_STATS = {
    "contributions": 686,
    "merged_prs": 90,
    "public_repos": 15,
    "original_repos": 6,
    "fork_repos": 9,
    "external_repos": 8,
    "top_upstream": "FireworkSky/tML-Pocket-Launcher",
    "top_upstream_stars": 255,
    "languages": [
        {"name": "Rust", "pct": 49.6, "color": "#dea584"},
        {"name": "C#", "pct": 13.8, "color": "#7355dd"},
        {"name": "JavaScript", "pct": 11.2, "color": "#f1e05a"},
        {"name": "TypeScript", "pct": 9.5, "color": "#3178c6"},
        {"name": "Kotlin", "pct": 6.7, "color": "#A97BFF"},
        {"name": "Python", "pct": 3.6, "color": "#3572A5"},
        {"name": "C++", "pct": 2.5, "color": "#f34b7d"},
        {"name": "Other", "pct": 3.1, "color": "#8b949e"},
    ],
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    repositories(first: 100, ownerAffiliations: OWNER, privacy: PUBLIC) {
      totalCount
      nodes {
        name
        isFork
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node { name color }
          }
        }
      }
    }
    repositoriesContributedTo(
      first: 50
      contributionTypes: [COMMIT, PULL_REQUEST]
      includeUserRepositories: false
    ) {
      totalCount
      nodes {
        nameWithOwner
        stargazerCount
      }
    }
    pullRequests(states: MERGED) {
      totalCount
    }
    contributionsCollection {
      contributionCalendar {
        totalContributions
      }
    }
  }
}
"""


def get_token() -> str | None:
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if token:
        return token.strip()
    try:
        res = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if res.returncode == 0 and res.stdout.strip():
            return res.stdout.strip()
    except OSError:
        pass
    return None


def fetch_stats(token: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": USERNAME}}).encode("utf-8")
    req = urllib.request.Request(
        "https://api.github.com/graphql",
        data=payload,
        headers={
            "Authorization": f"bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "Khuraie-Profile-Generator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        body = json.loads(resp.read().decode("utf-8"))
    if "errors" in body:
        raise RuntimeError(f"GraphQL error: {body['errors']}")

    user = body["data"]["user"]
    repos = user["repositories"]["nodes"]
    public_repos = user["repositories"]["totalCount"]
    original_repos = sum(1 for r in repos if not r["isFork"])
    fork_repos = public_repos - original_repos

    totals: dict[str, int] = {}
    colors: dict[str, str] = {}
    for repo in repos:
        if repo["isFork"] or repo["name"].lower() == USERNAME.lower():
            continue
        for edge in repo["languages"]["edges"]:
            name = edge["node"]["name"]
            if name in SKIP_LANGUAGES:
                continue
            totals[name] = totals.get(name, 0) + int(edge["size"])
            if edge["node"].get("color"):
                colors[name] = edge["node"]["color"]

    grand = sum(totals.values()) or 1
    ranked = sorted(totals.items(), key=lambda kv: -kv[1])
    top7 = ranked[:7]
    rest_bytes = sum(v for _, v in ranked[7:])
    languages = [
        {"name": k, "pct": round(v * 100.0 / grand, 1), "color": colors.get(k, "#8b949e")}
        for k, v in top7
    ]
    if rest_bytes > 0:
        languages.append({"name": "Other", "pct": round(rest_bytes * 100.0 / grand, 1), "color": "#8b949e"})

    # Prefer the flagship gameplay/runtime upstream repo (excluding curated awesome lists)
    ext_nodes = user["repositoriesContributedTo"]["nodes"]
    code_upstreams = [n for n in ext_nodes if "awesome-" not in n["nameWithOwner"].lower()]
    best_up = max(code_upstreams or ext_nodes, key=lambda n: n["stargazerCount"], default=None)

    return {
        "contributions": user["contributionsCollection"]["contributionCalendar"]["totalContributions"],
        "merged_prs": user["pullRequests"]["totalCount"],
        "public_repos": public_repos,
        "original_repos": original_repos,
        "fork_repos": fork_repos,
        "external_repos": user["repositoriesContributedTo"]["totalCount"],
        "top_upstream": best_up["nameWithOwner"] if best_up else FALLBACK_STATS["top_upstream"],
        "top_upstream_stars": best_up["stargazerCount"] if best_up else FALLBACK_STATS["top_upstream_stars"],
        "languages": languages or FALLBACK_STATS["languages"],
    }


def render_portrait_lines(rows: list[list], palette: dict[str, str], x: int, y_start: float, dy: float) -> str:
    out: list[str] = []
    for idx, (chars, tiers) in enumerate(rows):
        y = y_start + idx * dy
        spans: list[str] = []
        run_tier: str | None = None
        run_buf: list[str] = []

        def flush() -> None:
            if not run_buf or run_tier is None:
                return
            text = escape("".join(run_buf))
            if run_tier == "B":
                spans.append(text)
            else:
                color = palette[run_tier]
                cls = ' class="cyan-glow"' if run_tier in ("C1", "C2") else ""
                spans.append(f'<tspan fill="{color}"{cls}>{text}</tspan>')

        for ch, tier in zip(chars, tiers):
            eff_tier = "B" if ch == " " else tier
            if eff_tier != run_tier:
                flush()
                run_tier = eff_tier
                run_buf = [ch]
            else:
                run_buf.append(ch)
        flush()
        out.append(f'    <text x="{x}" y="{y:.1f}" xml:space="preserve">{"".join(spans)}</text>')
    return "\n".join(out)


def render_wordmark(t: dict, x: int, y_start: float, dy: float) -> str:
    # Accent ONLY the leading 'K' and the dot of 'i' in electric avatar cyan.
    cyan_spans = [
        [(4, 9), (38, 39)],   # row 0: __ __ and _ above i
        [(3, 9), (37, 40)],   # row 1: / //_/ and (_)
        [(2, 7)],             # row 2: / ,<
        [(1, 7)],             # row 3: / /| |
        [(0, 7)],             # row 4: /_/ |_|
    ]
    lines: list[str] = []
    for idx, line in enumerate(WORDMARK):
        y = y_start + idx * dy
        pos = 0
        parts: list[str] = []
        for s, e in cyan_spans[idx]:
            if s > pos:
                parts.append(escape(line[pos:s]))
            parts.append(f'<tspan fill="{t["wordmark_slash"]}">{escape(line[s:e])}</tspan>')
            pos = e
        if pos < len(line):
            parts.append(escape(line[pos:]))
        lines.append(
            f'    <text x="{x}" y="{y:.1f}" fill="{t["wordmark"]}" xml:space="preserve">{"".join(parts)}</text>'
        )
    return "\n".join(lines)


def dot_row(key: str, val: str, width: int, t: dict, x: int, y: float, highlight_val: bool = False) -> str:
    dots_n = max(2, width - len(key) - len(val) - 2)
    dots = "." * dots_n
    val_fill = t["accent_bright"] if highlight_val else t["text"]
    val_weight = ' font-weight="600"' if highlight_val else ""
    return (
        f'    <text x="{x}" y="{y:.1f}" xml:space="preserve">'
        f'<tspan fill="{t["accent"]}">{escape(key)}</tspan>'
        f'<tspan fill="{t["dim"]}"> {dots} </tspan>'
        f'<tspan fill="{val_fill}"{val_weight}>{escape(val)}</tspan>'
        f"</text>"
    )


def render_hero(theme_name: str, stats: dict, portrait: dict, synced_date: str) -> str:
    t = THEMES[theme_name]
    rows = portrait[theme_name]
    portrait_svg = render_portrait_lines(rows, t["portrait"], x=27, y_start=59.0, dy=12.2)
    wordmark_svg = render_wordmark(t, x=422, y_start=58.0, dy=12.6)

    spec_rows = [
        ("targets", "Android ARM64/32 · Windows · Linux", False),
        ("languages", "Rust · C# · C/C++ · Kotlin · TS · JS", False),
        ("runtimes", ".NET / CoreCLR · FNA · MonoMod · egui", False),
        ("graphics", "Vulkan (DXVK) · GL4ES · FNA3D", False),
        ("tooling", "Android NDK · CMake · Firefox AMO", False),
        ("flagships", "BlazingDL · tML Preview · dsh-mistral-vibe", False),
    ]
    specs_svg = "\n".join(
        dot_row(k, v, 64, t, x=422, y=184.0 + i * 18.5, highlight_val=hl)
        for i, (k, v, hl) in enumerate(spec_rows)
    )

    up_label = f"{stats['top_upstream']} ({stats['top_upstream_stars']} stars)"
    if len(up_label) > 46:
        up_label = f"{stats['top_upstream'].split('/')[-1]} ({stats['top_upstream_stars']} stars)"

    tel_rows = [
        ("contributions", f"{stats['contributions']:,} (past 12 months)", True),
        ("merged.prs", f"{stats['merged_prs']:,} across {stats['external_repos']} upstream repos", False),
        ("repositories", f"{stats['public_repos']} public ({stats['original_repos']} original · {stats['fork_repos']} forks)", False),
        ("top.upstream", up_label, False),
    ]
    telemetry_svg = "\n".join(
        dot_row(k, v, 64, t, x=422, y=332.0 + i * 19.0, highlight_val=hl)
        for i, (k, v, hl) in enumerate(tel_rows)
    )

    swatches = "\n".join(
        f'    <rect x="{744 + i * 24}" y="434" width="18" height="8" rx="1" fill="{c}"/>'
        for i, c in enumerate(t["swatches"])
    )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 456" width="920" height="456" role="img" aria-label="Khuraie — Systems Engineering &amp; Runtime Porting Profile">
  <defs>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Cascadia Mono', 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace; white-space: pre; }}
      .ascii {{ font-size: 11.2px; letter-spacing: 0px; }}
      .wordmark {{ font-size: 10.6px; font-weight: 700; }}
      .spec {{ font-size: 11.6px; }}
      .chrome {{ font-size: 11px; letter-spacing: 0.4px; }}
      .section {{ font-size: 10.5px; font-weight: 700; letter-spacing: 1.4px; }}
      .sub {{ font-size: 11.4px; letter-spacing: 0.2px; }}
      .blink {{ animation: cursorBlink 1.15s steps(1, end) infinite; }}
      .pulse {{ animation: dotPulse 2.8s ease-in-out infinite; }}
      @keyframes cursorBlink {{
        0%, 49% {{ opacity: 1; }}
        50%, 100% {{ opacity: 0; }}
      }}
      @keyframes dotPulse {{
        0%, 100% {{ opacity: 1; }}
        50% {{ opacity: 0.35; }}
      }}
    </style>
    <clipPath id="frame-clip">
      <rect x="0" y="0" width="920" height="456" rx="6" ry="6"/>
    </clipPath>
  </defs>

  <g clip-path="url(#frame-clip)">
    <!-- Base canvas & ASCII bay -->
    <rect width="920" height="456" fill="{t['bg']}"/>
    <rect x="5" y="34" width="393" height="388" fill="{t['bay_bg']}"/>

    <!-- Electric Avatar Cyan leading rail -->
    <rect x="0" y="0" width="5" height="456" fill="{t['accent']}"/>

    <!-- Architectural hairline rules -->
    <line x1="5" y1="34" x2="920" y2="34" stroke="{t['rule']}" stroke-width="1"/>
    <line x1="398" y1="34" x2="398" y2="422" stroke="{t['rule']}" stroke-width="1"/>
    <line x1="5" y1="422" x2="920" y2="422" stroke="{t['rule']}" stroke-width="1"/>
    <line x1="422" y1="145" x2="896" y2="145" stroke="{t['rule']}" stroke-width="1"/>
    <line x1="422" y1="295" x2="896" y2="295" stroke="{t['rule']}" stroke-width="1"/>

    <!-- Subtle portrait bay corner reticles -->
    <path d="M 15 50 L 15 43 L 22 43 M 388 50 L 388 43 L 381 43 M 15 406 L 15 413 L 22 413 M 388 406 L 388 413 L 381 413"
          fill="none" stroke="{t['border']}" stroke-width="1"/>

    <!-- Top terminal chrome -->
    <text x="22" y="21" class="mono chrome" xml:space="preserve"><tspan fill="{t['accent']}">▸</tspan> <tspan fill="{t['text']}" font-weight="700">khuraie@sys</tspan><tspan fill="{t['dim']}">:</tspan><tspan fill="{t['accent']}">~/profile</tspan></text>
    <text x="878" y="21" text-anchor="end" class="mono chrome" fill="{t['dim']}">SYSTEMS · RUNTIME PORTING · MOBILE GRAPHICS</text>
    <circle cx="894" cy="17" r="3.5" fill="{t['accent']}" class="pulse"/>

    <!-- Left pane: custom monochrome + #00A5FF cyan-slash ASCII portrait -->
    <g class="mono ascii">
{portrait_svg}
    </g>

    <!-- Right pane: slant ASCII wordmark -->
    <g class="mono wordmark">
{wordmark_svg}
    </g>
    <rect x="816" y="47" width="80" height="19" rx="2" fill="{t['accent_soft']}" stroke="{t['accent']}" stroke-width="0.8"/>
    <text x="856" y="60" text-anchor="middle" class="mono" font-size="9.5" font-weight="700" fill="{t['accent']}" letter-spacing="0.8">SYS // DEV</text>

    <text x="422" y="131" class="mono sub" xml:space="preserve"><tspan fill="{t['accent']}">//</tspan> <tspan fill="{t['muted']}">native tools · runtime porting · mobile graphics pipelines</tspan></text>

    <!-- Section 01: Environment -->
    <text x="422" y="164" class="mono section" xml:space="preserve"><tspan fill="{t['accent']}">01 //</tspan> <tspan fill="{t['dim']}">ENVIRONMENT</tspan></text>
    <g class="mono spec">
{specs_svg}
    </g>

    <!-- Section 02: Live Telemetry -->
    <text x="422" y="313" class="mono section" xml:space="preserve"><tspan fill="{t['accent']}">02 //</tspan> <tspan fill="{t['dim']}">LIVE TELEMETRY</tspan></text>
    <g class="mono spec">
{telemetry_svg}
    </g>

    <!-- Bottom status bar -->
    <text x="22" y="443" class="mono chrome" xml:space="preserve"><tspan fill="{t['accent']}" font-weight="700">❯</tspan> <tspan fill="{t['muted']}">neofetch --khuraie --live</tspan> <tspan fill="{t['accent']}" class="blink">█</tspan></text>
    <text x="728" y="443" text-anchor="end" class="mono chrome" fill="{t['dim']}">SYNCED {escape(synced_date)}</text>
{swatches}
  </g>

  <!-- Crisp outer border -->
  <rect x="0.5" y="0.5" width="919" height="455" rx="6" ry="6" fill="none" stroke="{t['border']}" stroke-width="1"/>
</svg>
"""


def render_languages(theme_name: str, stats: dict, synced_date: str) -> str:
    t = THEMES[theme_name]
    langs = stats["languages"][:8]
    total_pct = sum(item["pct"] for item in langs) or 100.0

    bar_x = 24.0
    bar_w = 872.0
    gap = 3.0
    usable_w = bar_w - gap * max(0, len(langs) - 1)

    segments: list[str] = []
    cx = bar_x
    for idx, item in enumerate(langs):
        seg_w = max(6.0, usable_w * (item["pct"] / total_pct))
        if idx == len(langs) - 1:
            seg_w = max(4.0, (bar_x + bar_w) - cx)
        color = t["lang_other"] if item["name"] == "Other" else item["color"]
        segments.append(
            f'    <rect x="{cx:.1f}" y="42" width="{seg_w:.1f}" height="10" rx="1.5" fill="{color}"/>'
        )
        cx += seg_w + gap

    legend_items: list[str] = []
    col_w = 226.0
    for idx, item in enumerate(langs):
        col = idx % 4
        row = idx // 4
        lx = 24.0 + col * col_w
        ly = 78.0 + row * 23.0
        color = t["lang_other"] if item["name"] == "Other" else item["color"]
        name = item["name"]
        pct_str = f"{item['pct']:.1f}%"
        dots = "." * max(2, 23 - len(name) - len(pct_str))
        legend_items.append(
            f'    <rect x="{lx:.1f}" y="{ly - 8.5:.1f}" width="8" height="8" rx="1.5" fill="{color}"/>\n'
            f'    <text x="{lx + 15:.1f}" y="{ly:.1f}" class="mono legend" xml:space="preserve">'
            f'<tspan fill="{t["text"]}">{escape(name)}</tspan>'
            f'<tspan fill="{t["dim"]}"> {dots} </tspan>'
            f'<tspan fill="{t["muted"]}">{pct_str}</tspan></text>'
        )

    return f"""<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 920 120" width="920" height="120" role="img" aria-label="Khuraie — Codebase Language Footprint">
  <defs>
    <style>
      .mono {{ font-family: 'JetBrains Mono', 'Cascadia Mono', 'SFMono-Regular', Consolas, 'Liberation Mono', Menlo, monospace; white-space: pre; }}
      .section {{ font-size: 10.5px; font-weight: 700; letter-spacing: 1.4px; }}
      .chrome {{ font-size: 10.5px; letter-spacing: 0.4px; }}
      .legend {{ font-size: 11.8px; }}
    </style>
    <clipPath id="lang-clip">
      <rect x="0" y="0" width="920" height="120" rx="6" ry="6"/>
    </clipPath>
  </defs>

  <g clip-path="url(#lang-clip)">
    <rect width="920" height="120" fill="{t['bg']}"/>
    <rect x="0" y="0" width="5" height="120" fill="{t['accent']}"/>

    <text x="24" y="26" class="mono section" xml:space="preserve"><tspan fill="{t['accent']}">03 //</tspan> <tspan fill="{t['dim']}">CODEBASE FOOTPRINT</tspan></text>
    <text x="896" y="26" text-anchor="end" class="mono chrome" fill="{t['dim']}">ORIGINAL PUBLIC REPOS · {escape(synced_date)}</text>

    <!-- Precision segmented bar -->
{chr(10).join(segments)}

    <!-- Aligned 2x4 legend -->
{chr(10).join(legend_items)}
  </g>

  <rect x="0.5" y="0.5" width="919" height="119" rx="6" ry="6" fill="none" stroke="{t['border']}" stroke-width="1"/>
</svg>
"""


def main() -> int:
    offline = "--offline" in sys.argv
    portrait = json.loads(PORTRAIT_PATH.read_text(encoding="utf-8"))
    synced_date = dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d")

    stats = FALLBACK_STATS
    if not offline:
        token = get_token()
        if token:
            try:
                stats = fetch_stats(token)
            except Exception as exc:  # noqa: BLE001
                print(f"[warn] GitHub GraphQL fetch failed ({exc}); using fallback stats", file=sys.stderr)
        else:
            print("[warn] No GITHUB_TOKEN or gh auth token; using fallback stats", file=sys.stderr)

    ASSETS.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        hero_svg = render_hero(theme, stats, portrait, synced_date)
        langs_svg = render_languages(theme, stats, synced_date)
        ET.fromstring(hero_svg)
        ET.fromstring(langs_svg)
        (ASSETS / f"hero-{theme}.svg").write_text(hero_svg, encoding="utf-8")
        (ASSETS / f"languages-{theme}.svg").write_text(langs_svg, encoding="utf-8")

    print(
        f"Generated SVGs ({synced_date}): "
        f"{stats['contributions']} contribs, {stats['merged_prs']} merged PRs, "
        f"{stats['public_repos']} public repos ({stats['original_repos']} original)"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
