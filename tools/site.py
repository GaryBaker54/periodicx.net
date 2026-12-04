#!/usr/bin/env python3
"""Rebuild the generated parts of periodicx.net from the pages in posts/.

Run from the repo root after adding or changing a post:

    python3 tools/site.py

It is safe to run any number of times. It rewrites:
  - the SEO block in the <head> of index.html and every post
    (canonical link, link-preview tags, structured data, icons, feed link)
  - the Writing list in index.html, newest first
  - sitemap.xml and feed.xml

Each post page must have a <title>, a <meta name="description">, an <h1>
and a <p class="date">Month D, YYYY</p>. Only posts that exist in posts/
are listed, so a post that is still on its own branch is never listed early.
"""
import datetime as dt
import html
import json
import pathlib
import re
import sys
from email.utils import format_datetime
from xml.sax.saxutils import escape

SITE = "https://periodicx.net"
AUTHOR = "Gary Baker"
SITE_NAME = "PeriodicX"
OG_IMAGE = SITE + "/og.png"
FEED_TITLE = "Gary Baker · PeriodicX"
FEED_DESC = "Gary Baker on building Scrybe, a privacy tool that runs on your own machine."
# Cloudflare Web Analytics site token. Public by design: it appears in every page.
CF_BEACON_TOKEN = "5afdf555a786434888b3cca0b77a3f30"
POST_TIME = dt.time(8, 45, tzinfo=dt.timezone(dt.timedelta(hours=-5)))

ROOT = pathlib.Path(__file__).resolve().parent.parent
SEO_START, SEO_END = "<!-- seo -->", "<!-- /seo -->"


def grab(pattern, text, what, page):
    m = re.search(pattern, text, re.S)
    if not m:
        sys.exit(f"{page}: no {what} found")
    return html.unescape(m.group(1).strip())


def read_post(path):
    text = path.read_text()
    date_s = grab(r'<p class="date">(.*?)</p>', text, "date", path.name)
    return {
        "path": path,
        "slug": path.stem,
        "url": f"{SITE}/posts/{path.stem}",
        "title": grab(r"<h1>(.*?)</h1>", text, "h1", path.name),
        "desc": grab(r'<meta name="description" content="(.*?)">', text, "description", path.name),
        "date_s": date_s,
        "date": dt.datetime.strptime(date_s, "%B %d, %Y").date(),
    }


def attr(s):
    return html.escape(s, quote=True)


def seo_block(url, title, desc, og_type, ld, extra=""):
    ld_json = json.dumps(ld, ensure_ascii=False, indent=1).replace("</", "<\\/")
    return f"""{SEO_START}
<link rel="canonical" href="{url}">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="alternate" type="application/rss+xml" title="{attr(FEED_TITLE)}" href="/feed.xml">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{attr(title)}">
<meta property="og:description" content="{attr(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{OG_IMAGE}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="PeriodicX tile: Px, 1999. Gary Baker, personal AI that runs on your own machine.">
{extra}<meta name="twitter:card" content="summary_large_image">
<script type="application/ld+json">
{ld_json}
</script>
<script type="module" src="https://static.cloudflareinsights.com/beacon.min.js" data-cf-beacon='{{"token": "{CF_BEACON_TOKEN}"}}'></script>
{SEO_END}"""


def put_seo(text, block, page):
    if SEO_START in text:
        return re.sub(re.escape(SEO_START) + ".*?" + re.escape(SEO_END), lambda m: block, text, flags=re.S)
    anchor = re.search(r'<meta name="description" content=".*?">\n', text)
    if not anchor:
        sys.exit(f"{page}: no description meta to anchor the SEO block")
    return text[: anchor.end()] + block + "\n" + text[anchor.end():]


def person():
    return {"@type": "Person", "name": AUTHOR, "url": SITE + "/",
            "image": SITE + "/gary.jpg",
            "sameAs": ["https://github.com/GaryBaker54",
                       "https://www.linkedin.com/in/baker-gary/"]}


def main():
    posts = sorted((read_post(p) for p in (ROOT / "posts").glob("*.html")),
                   key=lambda p: p["date"], reverse=True)

    for p in posts:
        published = dt.datetime.combine(p["date"], POST_TIME).isoformat()
        ld = {"@context": "https://schema.org", "@type": "BlogPosting",
              "headline": p["title"], "description": p["desc"], "url": p["url"],
              "mainEntityOfPage": p["url"], "datePublished": published,
              "image": OG_IMAGE, "author": person()}
        extra = (f'<meta property="article:published_time" content="{published}">\n'
                 f'<meta property="article:author" content="{AUTHOR}">\n')
        block = seo_block(p["url"], p["title"], p["desc"], "article", ld, extra)
        p["path"].write_text(put_seo(p["path"].read_text(), block, p["path"].name))

    index = ROOT / "index.html"
    text = index.read_text()
    title = grab(r"<title>(.*?)</title>", text, "title", "index.html")
    desc = grab(r'<meta name="description" content="(.*?)">', text, "description", "index.html")
    ld = {"@context": "https://schema.org", **person(), "description": desc}
    text = put_seo(text, seo_block(SITE + "/", title, desc, "website", ld), "index.html")
    items = "".join(
        f'  <p><a href="/posts/{p["slug"]}">{html.escape(p["title"], quote=False)}</a> '
        f'<span class="aside">· {p["date_s"]}</span></p>\n' for p in posts)
    text, n = re.subn(r'(<h2[^>]*>Writing</h2>\n)(?:  <p><a href="/posts/.*?</p>\n)*',
                      lambda m: m.group(1) + items, text)
    if n != 1:
        sys.exit("index.html: Writing list not found")
    index.write_text(text)

    newest = posts[0]["date"].isoformat() if posts else dt.date.today().isoformat()
    urls = [(SITE + "/", newest)] + [(p["url"], p["date"].isoformat()) for p in posts]
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in urls)
        + "</urlset>\n")

    def pub(p):
        return format_datetime(dt.datetime.combine(p["date"], POST_TIME))
    feed_items = "".join(
        f"""  <item>
    <title>{escape(p["title"])}</title>
    <link>{p["url"]}</link>
    <guid isPermaLink="true">{p["url"]}</guid>
    <pubDate>{pub(p)}</pubDate>
    <description>{escape(p["desc"])}</description>
  </item>
""" for p in posts)
    (ROOT / "feed.xml").write_text(f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>{escape(FEED_TITLE)}</title>
  <link>{SITE}/</link>
  <description>{escape(FEED_DESC)}</description>
  <language>en</language>
  <atom:link href="{SITE}/feed.xml" rel="self" type="application/rss+xml"/>
{feed_items}</channel>
</rss>
""")
    print(f"Updated index.html, sitemap.xml, feed.xml and {len(posts)} posts.")


if __name__ == "__main__":
    main()
