#!/usr/bin/env python3
"""Import Rashmi's writing from her two WordPress sites into src/content/writing/.

Sources (public WordPress REST API, read only):
  https://rashmibansal.in       Saturday Stories (2020-21), guest stories, essays (2020, 2024)
  https://dev.rashmibansal.in   stories from her books and advice to entrepreneurs (loaded 2024-25)

Run from the repo root:  python3 scripts/import_writing.py
It replaces every file in src/content/writing/. Test posts on the dev site are skipped.
"""
import html, json, os, re, shutil, urllib.request
from html.parser import HTMLParser

OUT = 'src/content/writing'
UA = {'User-Agent': 'Mozilla/5.0 (site import)'}
FIELDS = 'id,date,slug,title,content,categories,link'


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
        return json.load(r)


def posts(host):
    out, page = [], 1
    while True:
        try:
            batch = get(f'https://{host}/wp-json/wp/v2/posts?per_page=100&page={page}&_fields={FIELDS}')
        except Exception:
            break
        if not batch:
            break
        out += batch
        page += 1
    return out


def cats(host):
    return {c['id']: c['name'] for c in get(f'https://{host}/wp-json/wp/v2/categories?per_page=100&_fields=id,name')}


KEEP = {'p', 'em', 'i', 'strong', 'b', 'br', 'h2', 'h3', 'blockquote', 'ul', 'ol', 'li', 'a', 'sup'}


class Clean(HTMLParser):
    """Keep reading markup only. Cover blocks (text over a decorative picture) become pull quotes.
    SoundCloud players (audio readings) are kept; other embeds and pictures are dropped."""

    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.out, self.stack = [], []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == 'div':
            cover = 'wp-block-cover' in (a.get('class') or '') and '__inner' not in (a.get('class') or '')
            self.stack.append('blockquote' if cover else None)
            if cover:
                self.out.append('<blockquote>')
            return
        if tag == 'iframe':
            src = a.get('src') or ''
            if 'soundcloud.com' in src:
                self.out.append(f'<div class="audio"><iframe title="Listen to this story" loading="lazy" src="{src}"></iframe></div>')
            return
        if tag in KEEP:
            if tag == 'a' and a.get('href'):
                self.out.append(f'<a href="{a["href"]}">')
            elif tag != 'a':
                self.out.append(f'<{tag}>')

    def handle_endtag(self, tag):
        if tag == 'div':
            if self.stack and self.stack.pop():
                self.out.append('</blockquote>')
            return
        if tag in KEEP and tag != 'br':
            self.out.append(f'</{tag}>')

    def handle_startendtag(self, tag, attrs):
        if tag == 'br':
            self.out.append('<br>')
        else:
            self.handle_starttag(tag, attrs)

    def handle_data(self, d):
        self.out.append(d)

    def handle_entityref(self, n):
        self.out.append(f'&{n};')

    def handle_charref(self, n):
        self.out.append(f'&#{n};')


def clean(raw):
    c = Clean()
    c.feed(raw)
    s = ''.join(c.out)
    s = re.sub(r'<(p|h2|h3|blockquote|li)>\s*(&nbsp;|\s|<br>)*\s*</\1>', '', s)  # empty blocks
    s = re.sub(r'<blockquote>\s*</blockquote>', '', s)
    s = re.sub(r'\n{3,}', '\n\n', s)
    players = re.findall(r'<div class="audio">.*?</div>', s)  # audio readings go first
    s = ''.join(players) + '\n\n' + re.sub(r'<div class="audio">.*?</div>', '', s) if players else s
    return s.strip()


def text(s):
    t = html.unescape(re.sub(r'<[^>]+>', ' ', s))
    return re.sub(r'\s+', ' ', t).strip()


def excerpt(body):
    b = re.sub(r'<blockquote>.*?</blockquote>|<h[23]>.*?</h[23]>', ' ', body, flags=re.S)
    b = re.sub(r'(<br>\s*)+', ' / ', b)  # keep poem line breaks readable
    t = text(b)
    t = re.sub(r'^by Rashmi Bansal\s*', '', t)
    return t[:220].rsplit(' ', 1)[0] + ('…' if len(t) > 220 else '')


def yaml(s):
    return json.dumps(s, ensure_ascii=False)


def main():
    items = []
    lc = cats('rashmibansal.in')
    for p in posts('rashmibansal.in'):
        title = html.unescape(p['title']['rendered']).strip()
        names = {lc.get(c) for c in p['categories']}
        m = re.match(r'Saturday Story (\d+):\s*(.*)', title)
        if m:
            col, series, title = 'saturday-stories', int(m.group(1)), m.group(2).strip()
        elif 'Guest Story' in names:
            col, series, title = 'guest-stories', None, re.sub(r'^Guest Story:\s*', '', title)
        else:
            col, series = 'essays', None
        items.append(dict(p=p, title=title, col=col, series=series, source='rashmibansal.in', dated=True))

    dc = cats('dev.rashmibansal.in')
    for p in posts('dev.rashmibansal.in'):
        title = html.unescape(p['title']['rendered']).strip()
        names = {dc.get(c) for c in p['categories']}
        if re.search(r'\btest\s*$', title, re.I):
            continue  # placeholder test posts
        if 'Stories From Published Books' in names:
            col = 'from-the-books'
        elif 'Advice To Entrepreneurs' in names:
            col = 'advice'
        else:
            continue  # empty test posts
        items.append(dict(p=p, title=title, col=col, series=None, source='dev.rashmibansal.in', dated=False))

    shutil.rmtree(OUT, ignore_errors=True)
    os.makedirs(OUT)
    seen = set()
    for it in items:
        p = it['p']
        slug = p['slug']
        while slug in seen:
            slug += '-2'
        seen.add(slug)
        body = clean(p['content']['rendered'])
        audio = '<div class="audio">' in body
        words = len(text(body).split())
        fm = [
            '---',
            f'title: {yaml(it["title"])}',
            f'date: {p["date"][:19]}',
            f'category: {it["col"]}',
            f'excerpt: {yaml(excerpt(body))}',
            f'source: {yaml(p["link"])}',
            f'datedOriginal: {str(it["dated"]).lower()}',
            f'minutes: {max(1, round(words / 220))}',
        ]
        if it['series']:
            fm.append(f'series: {it["series"]}')
        if audio:
            fm.append('audio: true')
        fm.append('---')
        with open(f'{OUT}/{slug}.md', 'w') as f:
            f.write('\n'.join(fm) + '\n\n' + body + '\n')
    counts = {}
    for it in items:
        counts[it['col']] = counts.get(it['col'], 0) + 1
    print(len(items), 'pieces written to', OUT, counts)


if __name__ == '__main__':
    main()
