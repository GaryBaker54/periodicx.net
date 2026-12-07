#!/usr/bin/env python3
"""Rebuild the generated parts of periodicx.net from the pages in posts/.

Run from the repo root after adding or changing a post:

    python3 tools/site.py

It is safe to run any number of times. It rewrites:
  - the SEO block in the <head> of index.html and every post
    (canonical link, link-preview tags, structured data, icons, feed link)
  - the two blog sections on index.html, newest first
  - each blog's own page (scrybe/index.html, moon-bear/index.html) and feed
  - the back link on each post, which points to its blog
  - sitemap.xml and feed.xml (all posts)

Each post page must have a <title>, a <meta name="description">, an <h1>
a <p class="date">Month D, YYYY</p>
and should have <meta name="blog" content="scrybe"> or "moon-bear"
(a post without it counts as Scrybe). Only posts that exist in posts/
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
FEED_DESC = "Gary Baker on building Project Scrybe and Project Moon Bear."

# The blogs, in the order they appear on the home page. Post URLs stay /posts/<slug>
# whichever blog a post belongs to; the blog only decides where it is listed.
BLOGS = {
    "scrybe": {
        "name": "Project Scrybe",
        "intro": "Scrybe is a privacy tool that runs on your own machine. It finds the personal data in a file and protects it before you share the file.",
        "seo_desc": "Scrybe is a privacy tool that runs on your own machine. It finds the personal data in a file and protects it before you share the file.",
        "keywords": [],
    },
    "moon-bear": {
        "name": "Project Moon Bear",
        # "intro" is the text people see. "seo_desc" and "keywords" go only in the page head
        # (search snippets, link previews, structured data). Gary, 2026-12-07: visible text
        # never calls it a VMware replacement; "we will let other people call it that".
        "intro": "Project Moon Bear is an open-source platform for running and managing virtual machines on KVM, with tools to bring your existing virtual machines over.",
        "seo_desc": "Project Moon Bear: an open-source VMware replacement and free vCenter alternative on KVM and libvirt, with a migration tool for moving off VMware vSphere.",
        "keywords": [
            "VMware replacement", "open source VMware replacement", "open-source VMware alternative",
            "VMware alternative", "free VMware alternative", "VMware vSphere alternative",
            "vCenter alternative", "open source vCenter alternative", "vCenter replacement",
            "VMware alternative after Broadcom", "migrate from VMware", "VMware to KVM migration",
            "KVM management", "libvirt management", "virtualization management platform",
        ],
    },
}
DEFAULT_BLOG = "scrybe"
for _k, _b in BLOGS.items():
    _b["key"] = _k
    _b["path"] = f"/{_k}/"
    _b["url"] = f"https://periodicx.net/{_k}/"
    _b["feed"] = f"/{_k}/feed.xml"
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
    m = re.search(r'<meta name="blog" content="(.*?)">', text)
    blog = m.group(1) if m else DEFAULT_BLOG
    if blog not in BLOGS:
        sys.exit(f"{path.name}: unknown blog {blog!r}, expected one of {', '.join(BLOGS)}")
    return {
        "blog": blog,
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


def seo_block(url, title, desc, og_type, ld, extra="", feed="/feed.xml", feed_title=FEED_TITLE, keywords=()):
    ld_json = json.dumps(ld, ensure_ascii=False, indent=1).replace("</", "<\\/")
    kw = f'<meta name="keywords" content="{attr(", ".join(keywords))}">\n' if keywords else ""
    return f"""{SEO_START}
{kw}<link rel="canonical" href="{url}">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon-32.png">
<link rel="apple-touch-icon" href="/apple-touch-icon.png">
<link rel="alternate" type="application/rss+xml" title="{attr(feed_title)}" href="{feed}">
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:type" content="{og_type}">
<meta property="og:title" content="{attr(title)}">
<meta property="og:description" content="{attr(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{OG_IMAGE}">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:image:alt" content="PeriodicX tile: Px, 1999. Gary Baker.">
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
            "knowsAbout": ["Virtualization", "VMware vSphere", "VMware vCenter", "KVM",
                           "libvirt", "VMware alternatives", "VMware migration",
                           "Data privacy", "Personal AI"],
            "sameAs": ["https://github.com/GaryBaker54",
                       "https://www.linkedin.com/in/baker-gary/"]}


WRITING_START, WRITING_END = "<!-- writing -->", "<!-- /writing -->"


def post_line(p):
    return (f'  <p><a href="/posts/{p["slug"]}">{html.escape(p["title"], quote=False)}</a> '
            f'<span class="aside">· {p["date_s"]}</span></p>\n')


def put_writing(text, posts):
    """Rebuild the blog sections on the home page, one per blog, newest first."""
    parts = []
    for b in BLOGS.values():
        mine = [p for p in posts if p["blog"] == b["key"]]
        parts.append(f'  <h2 class="blog"><a href="{b["path"]}">{b["name"]}</a></h2>\n'
                     f'  <p class="aside">{html.escape(b["intro"], quote=False)}</p>\n'
                     + ("".join(post_line(p) for p in mine) or '  <p class="aside">First post coming soon.</p>\n'))
    block = WRITING_START + "\n" + "\n".join(parts) + "  " + WRITING_END
    if WRITING_START in text:
        return re.sub(re.escape(WRITING_START) + ".*?" + re.escape(WRITING_END), lambda m: block, text, flags=re.S)
    # First run: replace the old single "Writing" list.
    text, n = re.subn(r'<h2[^>]*>Writing</h2>\n(?:  <p><a href="/posts/.*?</p>\n)*',
                      lambda m: block + "\n", text)
    if n != 1:
        sys.exit("index.html: Writing section not found")
    return text


def feed(title, link, desc, self_url, posts):
    def pub(p):
        return format_datetime(dt.datetime.combine(p["date"], POST_TIME))
    items = "".join(f"""  <item>
    <title>{escape(p["title"])}</title>
    <link>{p["url"]}</link>
    <guid isPermaLink="true">{p["url"]}</guid>
    <pubDate>{pub(p)}</pubDate>
    <category>{escape(BLOGS[p["blog"]]["name"])}</category>
    <description>{escape(p["desc"])}</description>
  </item>
""" for p in posts)
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
<channel>
  <title>{escape(title)}</title>
  <link>{link}</link>
  <description>{escape(desc)}</description>
  <language>en</language>
  <atom:link href="{self_url}" rel="self" type="application/rss+xml"/>
{items}</channel>
</rss>
"""


def blog_page(b, posts, style, links):
    title = f'{b["name"]} · {AUTHOR}'
    ld = {"@context": "https://schema.org", "@type": "Blog", "name": b["name"],
          "description": b["seo_desc"], "url": b["url"], "author": person(),
          "blogPost": [{"@type": "BlogPosting", "headline": p["title"], "url": p["url"],
                        "datePublished": dt.datetime.combine(p["date"], POST_TIME).isoformat()}
                       for p in posts]}
    if b["keywords"]:
        ld["keywords"] = ", ".join(b["keywords"])
    seo = seo_block(b["url"], title, b["seo_desc"], "website", ld, "", b["feed"], title, b["keywords"])
    items = "".join(post_line(p) for p in posts) or '  <p class="aside">First post coming soon.</p>\n'
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<!-- Generated by tools/site.py. Do not edit by hand. -->
<title>{html.escape(title, quote=False)}</title>
<meta name="description" content="{attr(b["seo_desc"])}">
{seo}
{style}
</head>
<body>
<main>
  <a class="back" href="/">&larr; {AUTHOR}</a>

  <h1>{b["name"]}</h1>
  <p>{html.escape(b["intro"], quote=False)}</p>

{items}
  <hr>
  <p><a href="{b["feed"]}">Follow by RSS</a></p>
  {links}
</main>
</body>
</html>
"""


def main():
    posts = sorted((read_post(p) for p in (ROOT / "posts").glob("*.html")),
                   key=lambda p: p["date"], reverse=True)

    for p in posts:
        published = dt.datetime.combine(p["date"], POST_TIME).isoformat()
        ld = {"@context": "https://schema.org", "@type": "BlogPosting",
              "headline": p["title"], "description": p["desc"], "url": p["url"],
              "mainEntityOfPage": p["url"], "datePublished": published,
              "image": OG_IMAGE, "author": person(),
              "isPartOf": {"@type": "Blog", "name": BLOGS[p["blog"]]["name"], "url": BLOGS[p["blog"]]["url"]}}
        if BLOGS[p["blog"]]["keywords"]:
            ld["keywords"] = ", ".join(BLOGS[p["blog"]]["keywords"])
        extra = (f'<meta property="article:published_time" content="{published}">\n'
                 f'<meta property="article:author" content="{AUTHOR}">\n')
        b = BLOGS[p["blog"]]
        block = seo_block(p["url"], p["title"], p["desc"], "article", ld, extra,
                          b["feed"], f'{b["name"]} · {AUTHOR}', b["keywords"])
        text = put_seo(p["path"].read_text(), block, p["path"].name)
        text, n = re.subn(r'<a class="back" href="[^"]*">.*?</a>',
                          lambda m: f'<a class="back" href="{b["path"]}">&larr; {b["name"]}</a>', text)
        if n != 1:
            sys.exit(f'{p["path"].name}: back link not found')
        p["path"].write_text(text)

    index = ROOT / "index.html"
    text = index.read_text()
    style = grab(r"(<style>.*?</style>)", text, "style", "index.html")
    links = grab(r'(<ul class="links">.*?</ul>)', text, "links", "index.html")
    title = grab(r"<title>(.*?)</title>", text, "title", "index.html")
    desc = grab(r'<meta name="description" content="(.*?)">', text, "description", "index.html")
    ld = {"@context": "https://schema.org", **person(), "description": desc}
    home_kw = [k for b in BLOGS.values() for k in b["keywords"]]
    text = put_seo(text, seo_block(SITE + "/", title, desc, "website", ld, keywords=home_kw), "index.html")
    text = put_writing(text, posts)
    index.write_text(text)

    newest = posts[0]["date"].isoformat() if posts else "2026-11-03"
    urls = [(SITE + "/", newest)]
    for b in BLOGS.values():
        mine = [p for p in posts if p["blog"] == b["key"]]
        urls.append((b["url"], mine[0]["date"].isoformat() if mine else newest))
    urls += [(p["url"], p["date"].isoformat()) for p in posts]
    (ROOT / "sitemap.xml").write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "".join(f"  <url><loc>{u}</loc><lastmod>{d}</lastmod></url>\n" for u, d in urls)
        + "</urlset>\n")

    (ROOT / "feed.xml").write_text(feed(FEED_TITLE, SITE + "/", FEED_DESC, SITE + "/feed.xml", posts))
    for b in BLOGS.values():
        mine = [p for p in posts if p["blog"] == b["key"]]
        folder = ROOT / b["key"]
        folder.mkdir(exist_ok=True)
        (folder / "feed.xml").write_text(
            feed(f'{b["name"]} · {AUTHOR}', b["url"], b["intro"], SITE + b["feed"], mine))
        (folder / "index.html").write_text(blog_page(b, mine, style, links))

    print(f"Updated index.html, {len(BLOGS)} blog pages, sitemap.xml, feeds and {len(posts)} posts.")


if __name__ == "__main__":
    main()
