#!/usr/bin/env python3
"""
fxarena.cgi - fxtwitter-style embed proxy for are.na video blocks.

Uploading a video to are.na gives you a block page Discord won't unfurl as a
playable video. Point Discord at this CGI instead and it unfurls an inline
player; humans get bounced to the real are.na page.

tilde.club format: drop this file in ~/public_html/cgi-bin/, chmod +x it.

Usage (any of):
  https://tilde.club/~you/cgi-bin/fxarena.cgi/block/12345678
  https://tilde.club/~you/cgi-bin/fxarena.cgi/12345678
  https://tilde.club/~you/cgi-bin/fxarena.cgi?id=12345678
  https://tilde.club/~you/cgi-bin/fxarena.cgi?url=https://www.are.na/block/12345678
"""

import html
import json
import os
import re
import sys
import urllib.request
import urllib.error

API = "https://api.are.na/v2/blocks/{}"
PAGE = "https://www.are.na/block/{}"

BOT_UA = (
    "discordbot", "twitterbot", "facebookexternalhit", "slackbot",
    "telegrambot", "whatsapp", "linkedinbot", "redditbot", "applebot",
    "googlebot", "bingbot", "embedly", "iframely",
)


def get_block_id():
    """Pull the block id out of PATH_INFO or QUERY_STRING, whatever shape it takes."""
    raw = (os.environ.get("PATH_INFO") or "") + "&" + (os.environ.get("QUERY_STRING") or "")
    m = re.search(r"(?:are\.na/(?:block|channel/[^/]+/block)/?|[?&](?:id|u|url|block)=|/)?"
                  r"(\d{5,12})", raw)
    return m.group(1) if m else None


def respond(status, headers, body=""):
    out = sys.stdout
    out.write(f"Status: {status}\r\n")
    for k, v in headers.items():
        out.write(f"{k}: {v}\r\n")
    out.write("\r\n")
    out.write(body)


def redirect(url):
    respond("302 Found", {
        "Location": url,
        "Cache-Control": "public, max-age=300",
    })


def fetch_block(block_id):
    req = urllib.request.Request(
        API.format(block_id),
        headers={"User-Agent": "fxarena/1.0 (embed proxy)", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)
    except (urllib.error.URLError, urllib.error.HTTPError, ValueError, TimeoutError):
        return None


def embed_page(block_id, block):
    att = block.get("attachment") or {}
    video = att.get("url") or ""
    ctype = att.get("content_type") or "video/mp4"
    size = att.get("file_size_display") or ""

    title = block.get("title") or "Untitled"
    desc = (block.get("description") or "").strip()
    user = (block.get("user") or {}).get("username") or "someone"
    if not desc:
        desc = f"block by {user}"
    if size:
        desc = f"{desc} · {size}"

    thumb = ""
    for key in ("large", "display", "square", "thumb", "original"):
        u = ((block.get("image") or {}).get(key) or {}).get("url")
        if u:
            thumb = u
            break

    e_title = html.escape(title, quote=True)
    e_desc = html.escape(desc, quote=True)
    e_video = html.escape(video, quote=True)
    e_ctype = html.escape(ctype, quote=True)
    e_thumb = html.escape(thumb, quote=True)
    e_page = html.escape(PAGE.format(block_id), quote=True)

    tags = [
        '<meta charset="utf-8">',
        f'<title>{e_title} - are.na</title>',
        '<meta property="og:type" content="video.other">',
        '<meta property="og:site_name" content="are.na">',
        f'<meta property="og:title" content="{e_title}">',
        f'<meta property="og:description" content="{e_desc}">',
        f'<meta property="og:url" content="{e_page}">',
        f'<meta property="og:video" content="{e_video}">',
        f'<meta property="og:video:secure_url" content="{e_video}">',
        f'<meta property="og:video:type" content="{e_ctype}">',
        '<meta name="twitter:card" content="player">',
        f'<meta name="twitter:title" content="{e_title}">',
        f'<meta name="twitter:description" content="{e_desc}">',
        f'<meta name="twitter:player" content="{e_video}">',
    ]
    if thumb:
        tags.append(f'<meta property="og:image" content="{e_thumb}">')
        tags.append(f'<meta name="twitter:image" content="{e_thumb}">')

    body = (
        "<!doctype html>\n<html><head>\n" + "\n".join(tags) +
        f'\n</head><body><a href="{e_page}">view on are.na</a></body></html>'
    )
    respond("200 OK", {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=3600",
    }, body)


def usage_page():
    body = """<!doctype html>
<html><head><meta charset="utf-8"><title>fxarena</title></head>
<body>
<h1>fxarena</h1>
<p>fxtwitter for are.na videos. Give it a block:</p>
<ul>
  <li><code>fxarena.cgi/block/12345678</code></li>
  <li><code>fxarena.cgi?id=12345678</code></li>
  <li><code>fxarena.cgi?url=https://www.are.na/block/12345678</code></li>
</ul>
<p>Paste the fxarena URL in Discord and the video embeds inline.
Non-video blocks just bounce to are.na.</p>
</body></html>"""
    respond("200 OK", {"Content-Type": "text/html; charset=utf-8"}, body)


def main():
    block_id = get_block_id()
    if not block_id:
        usage_page()
        return

    block = fetch_block(block_id)
    if not block:
        # API hiccup or private block: let are.na itself deal with it.
        redirect(PAGE.format(block_id))
        return

    att = block.get("attachment") or {}
    is_video = (att.get("url") or "") and "video" in (att.get("content_type") or "")
    if not is_video:
        # Images, text, links: are.na's own embeds are fine, don't get in the way.
        redirect(PAGE.format(block_id))
        return

    ua = (os.environ.get("HTTP_USER_AGENT") or "").lower()
    if any(bot in ua for bot in BOT_UA) or "raw" in (os.environ.get("QUERY_STRING") or ""):
        embed_page(block_id, block)
    else:
        redirect(PAGE.format(block_id))


if __name__ == "__main__":
    main()
