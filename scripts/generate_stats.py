#!/usr/bin/env python3
"""Generate lightweight GitHub profile SVGs using the GitHub GraphQL API."""
import base64
import html
import json
import os
from pathlib import Path
from urllib.request import Request, urlopen

from resvg_py import svg_to_bytes

ROOT = Path(__file__).resolve().parent.parent
LOGIN = os.environ.get('GH_LOGIN', 'wah-anggaaa')
TOKEN = os.environ['GITHUB_TOKEN']
QUERY = '''query($login: String!) {
  user(login: $login) {
    contributionsCollection {
      contributionCalendar {
        totalContributions
        weeks { contributionDays { date contributionCount } }
      }
    }
    repositories(first: 100, ownerAffiliations: OWNER, isFork: false, privacy: PUBLIC,
                 orderBy: {field: UPDATED_AT, direction: DESC}) {
      nodes { languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
        edges { size node { name } }
      } }
    }
  }
}'''


def fetch():
    body = json.dumps({'query': QUERY, 'variables': {'login': LOGIN}}).encode()
    request = Request('https://api.github.com/graphql', data=body, headers={
        'Authorization': 'Bearer ' + TOKEN, 'Content-Type': 'application/json',
        'User-Agent': 'profile-readme-generator'})
    with urlopen(request, timeout=30) as response:
        data = json.load(response)
    if data.get('errors') or not data.get('data', {}).get('user'):
        raise RuntimeError('GitHub API error: ' + str(data.get('errors', 'user not found')))
    return data['data']['user']


def svg(height, content):
    # Rasterize the static details once during generation. Animating a clip on
    # one image is much lighter on phones than clipping hundreds of text nodes.
    source = f'''<svg xmlns="http://www.w3.org/2000/svg" width="700" height="{height}" viewBox="0 0 700 {height}">
<style>text {{ font-family: "DejaVu Sans Mono"; fill: #c9d1d9 }} .muted {{ fill: #8b949e; font-size: 12px }} .big {{ fill: #f0f6fc; font-size: 46px; font-weight: 600 }} .small {{ font-size: 13px }} .label {{ fill: #8b949e; font-size: 11px; letter-spacing: 2px }}</style>
{content}
</svg>'''
    image = base64.b64encode(svg_to_bytes(svg_string=source, zoom=2, font_files=[str(ROOT / 'scripts/fonts/DejaVuSansMono.ttf'), str(ROOT / 'scripts/fonts/DejaVuSansMono-Bold.ttf')])).decode('ascii')
    return f'''<svg xmlns="http://www.w3.org/2000/svg" width="700" height="{height}" viewBox="0 0 700 {height}" role="img">
<defs><clipPath id="reveal"><rect width="700" height="{height}"><animate attributeName="width" values="0;700;700" keyTimes="0;0.3;1" dur="10s" repeatCount="indefinite"/></rect></clipPath></defs>
<image width="700" height="{height}" href="data:image/png;base64,{image}" clip-path="url(#reveal)"/>
</svg>'''


def generate(user):
    calendar = user['contributionsCollection']['contributionCalendar']
    weeks = calendar['weeks']
    days = [d for week in weeks for d in week['contributionDays']]
    totals = [sum(d['contributionCount'] for d in week['contributionDays']) for week in weeks]
    peak = max(totals, default=0) or 1
    points = ' '.join(f'{i * 688 / max(len(totals)-1, 1)+6:.1f},{142 - value * 48 / peak:.1f}' for i, value in enumerate(totals))
    active = sum(d['contributionCount'] > 0 for d in days)
    hero = f'''<text x="6" y="51" class="big">{calendar['totalContributions']}</text>
<text x="6" y="73" class="muted">contributions in the last year</text>
<text x="694" y="29" text-anchor="end" class="small">{active} active days</text>
<text x="694" y="50" text-anchor="end" class="muted">{max(totals, default=0)} best week</text>
<line x1="6" y1="143" x2="694" y2="143" stroke="#30363d"/>
<polyline class="graph" points="{points}" fill="none" stroke="#c9d1d9" stroke-width="2" stroke-linejoin="round"/>'''
    (ROOT / 'assets' / 'stats.svg').write_text(svg(155, hero), encoding='utf-8')

    runs, run = [], 0
    for day in days:
        run = run + 1 if day['contributionCount'] else 0
        runs.append(run)
    # Today may still be in progress; a streak ending yesterday is current.
    current = runs[-1] if runs else 0
    if not current and len(runs) > 1:
        current = runs[-2]
    language_bytes = {}
    for repo in user['repositories']['nodes']:
        for edge in repo['languages']['edges']:
            name = edge['node']['name']
            language_bytes[name] = language_bytes.get(name, 0) + edge['size']
    top = sorted(language_bytes.items(), key=lambda x: x[1], reverse=True)[:5]
    total = sum(language_bytes.values()) or 1
    lines = [f'<text x="6" y="38" class="big">{current}</text>',
             '<text x="6" y="58" class="muted">current streak</text>',
             f'<text x="350" y="38" class="big">{max(runs, default=0)}</text>',
             '<text x="350" y="58" class="muted">longest streak in the last year</text>',
             '<line x1="330" y1="5" x2="330" y2="65" stroke="#30363d"/>',
             '<text x="6" y="99" class="label">TOP LANGUAGES · PUBLIC REPOSITORIES</text>']
    if not top:
        lines.append('<text x="6" y="125" class="muted">No language data yet.</text>')
    for i, (name, size) in enumerate(top):
        y = 125 + i * 26
        width = 390 * size / total
        lines.extend([f'<text x="6" y="{y}" class="small">{html.escape(name)}</text>',
                      f'<rect class="bar" x="150" y="{y-10}" width="{width:.1f}" height="8" rx="2" fill="#c9d1d9"/>',
                      f'<text x="560" y="{y}" class="muted">{size / total:.0%}</text>'])
    lines.append('<text x="6" y="280" class="label">THE YEAR · ONE CHARACTER PER DAY</text>')
    lines.append('<g class="calendar">')
    chars = '·░▒▓█'
    for i, week in enumerate(weeks):
        for d in week['contributionDays']:
            # Align partial weeks using the actual weekday, Sunday first.
            from datetime import date
            weekday = (date.fromisoformat(d['date']).weekday() + 1) % 7
            n = d['contributionCount']
            symbol = chars[0 if n == 0 else 1 if n < 3 else 2 if n < 6 else 3 if n < 10 else 4]
            lines.append(f'<text x="{6+i*12.6:.1f}" y="{305+weekday*15}" class="small">{symbol}</text>')
    lines.append('</g>')
    (ROOT / 'assets' / 'details.svg').write_text(svg(410, '\n'.join(lines)), encoding='utf-8')


if __name__ == '__main__':
    (ROOT / 'assets').mkdir(exist_ok=True)
    generate(fetch())
