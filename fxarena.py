#!/usr/bin/env python3
"""
fxarena.py - fxtwitter-style embed proxy for are.na videos and GIFs.

Uploading a video to are.na gives you a block page Discord won't unfurl as a
playable video. Point Discord at this CGI instead and it unfurls an inline
player. GIFs use the original animated image. Humans get bounced to are.na.

tilde.club format: drop this file in ~/public_html/cgi-bin/, chmod +x it.

Usage (any of):
  https://tilde.club/~you/cgi-bin/fxarena.py/block/12345678
  https://tilde.club/~you/cgi-bin/fxarena.py/12345678
  https://tilde.club/~you/cgi-bin/fxarena.py?id=12345678
  https://tilde.club/~you/cgi-bin/fxarena.py?url=https://www.are.na/block/12345678
"""

import html
import json
import os
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import parse_qs, urlsplit

API = "https://api.are.na/v3/blocks/{}"
PAGE = "https://www.are.na/block/{}"

BOT_UA = (
    "discordbot", "twitterbot", "facebookexternalhit", "slackbot",
    "telegrambot", "whatsapp", "linkedinbot", "redditbot", "applebot",
    "googlebot", "bingbot", "embedly", "iframely",
)


def get_block_id(query):
    """Return the last block-sized number in a path or are.na URL."""
    candidates = [os.environ.get("PATH_INFO", "")]
    raw_query = os.environ.get("QUERY_STRING", "")
    # A query containing only a block ID is a supported shorthand. Do not
    # treat numeric key=value parameters such as ?v=2 as block IDs.
    if re.fullmatch(r"[0-9]{5,12}", raw_query):
        candidates.append(raw_query)
    candidates.extend(query[key][0] for key in ("id", "u", "url", "block") if key in query)
    for candidate in candidates:
        try:
            url = urlsplit(candidate)
        except ValueError:
            continue
        if url.netloc and url.hostname not in {"are.na", "www.are.na"}:
            continue
        # Block URLs can include numeric channel IDs and digits in their slugs.
        # The block ID is the last path number that fits the API's ID shape.
        matches = re.findall(r"(?<![0-9])([0-9]{5,12})(?![0-9])", url.path)
        if matches:
            return matches[-1]
    return None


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
        "Vary": "User-Agent",
    })


def fetch_block(block_id):
    req = urllib.request.Request(
        API.format(block_id),
        headers={"User-Agent": "fxarena/1.1 (embed proxy)", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            block = json.load(r)
            return block if isinstance(block, dict) else None
    except (urllib.error.URLError, ValueError, TimeoutError):
        return None


def mime_type(item):
    return (item.get("content_type") or "").partition(";")[0].strip().lower()


def is_gif(item, url):
    # Some attachments are served as generic binary even with a .gif filename.
    mime = mime_type(item)
    return mime == "image/gif" or (
        mime in {"", "application/octet-stream"} and urlsplit(url).path.lower().endswith(".gif")
    )


def poster(image):
    # are.na provides the size of each resized variant separately.
    for variant in ("large", "medium", "small"):
        if (image.get(variant) or {}).get("src"):
            return image[variant]
    return image


def component_embed(title, desc, page, video):
    """Discord's legacy player hides descriptions; a media gallery can show both."""
    def plain_markdown(text):
        return re.sub(r"([\\`*_{}\[\]()#+.!|>~<>-])", r"\\\1", text)

    heading = f"**[{plain_markdown(' '.join(title.split())[:200])}]({page})**"
    text = {"type": 10, "content": ""}
    data = {"component": {"type": 17, "components": [
        text, {"type": 12, "items": [{"media": {"url": video}}]},
    ]}}
    # Escape '<' inside the script and keep payloads under Discord's 3,000-byte cap.
    excerpt = desc if len(desc) <= 1500 else desc[:1499].rstrip() + "…"
    while True:
        text["content"] = f"{heading}\n{plain_markdown(excerpt)}"
        payload = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
        if len(payload.encode("utf-8")) <= 3000:
            return f'<script id="discord:component-embed" type="application/json">{payload}</script>'
        if not excerpt:
            return ""
        excerpt = excerpt[:len(excerpt) // 2].rstrip() + "…" if len(excerpt) > 1 else ""


def embed_page(block_id, block, *, gif="", video="", ctype="", discord=False, force_video=False):
    title = block.get("title") or "Untitled"
    desc = ((block.get("description") or {}).get("plain") or "").strip()
    page = PAGE.format(block_id)
    e_page = html.escape(page, quote=True)
    image = block.get("image") or {}
    preview = poster(image) if video else image
    thumb = gif or preview.get("src")
    # A description card is the fallback if Discord cannot show the component embed.
    inline = bool(video and (force_video or not (discord and desc)))

    def meta(key, value):
        attr = "name" if key.startswith("twitter:") else "property"
        return f'<meta {attr}="{key}" content="{html.escape(str(value), quote=True)}">'

    tags = [
        '<meta charset="utf-8">',
        f'<title>{html.escape(title)} - are.na</title>',
        meta("og:type", "video.other" if inline else "website"),
        meta("og:site_name", "are.na"),
        meta("og:title", title),
        meta("og:url", page),
        meta("twitter:card", "player" if inline else "summary_large_image"),
        meta("twitter:title", title),
    ]
    if desc:
        tags.extend([meta("og:description", desc), meta("twitter:description", desc)])
    if inline:
        tags.extend([
            meta("og:video", video),
            meta("og:video:secure_url", video),
            meta("og:video:type", ctype),
            meta("twitter:player", video),
        ])
    elif video and discord and ctype in {"video/mp4", "video/webm", "video/quicktime"}:
        component = component_embed(title, desc, page, video)
        if component:
            tags.append(component)
    if thumb:
        tags.append(meta("og:image", thumb))
        if gif:
            tags.append(meta("og:image:type", "image/gif"))
        # Attachment GIFs can have a separate still poster, not the same dimensions.
        if not gif or gif == image.get("src"):
            for dimension in ("width", "height"):
                value = preview.get(dimension)
                if isinstance(value, int) and value > 0:
                    tags.append(meta(f"og:image:{dimension}", value))
        tags.append(meta("twitter:image", thumb))

    body = (
        "<!doctype html>\n<html><head>\n" + "\n".join(tags) +
        f'\n</head><body><a href="{e_page}">view on are.na</a></body></html>'
    )
    respond("200 OK", {
        "Content-Type": "text/html; charset=utf-8",
        "Cache-Control": "public, max-age=3600",
        "Vary": "User-Agent",
    }, body)


def usage_page():
    body = """<!doctype html>
<html><head><meta charset="utf-8"><title>fxarena</title></head>
<body>
<h1>fxarena</h1>
<p>fxtwitter for are.na videos and GIFs. Give it a block:</p>
<ul>
  <li><code>fxarena.py/block/12345678</code></li>
  <li><code>fxarena.py?id=12345678</code></li>
  <li><code>fxarena.py?url=https://www.are.na/block/12345678</code></li>
</ul>
<p>Paste the fxarena URL in Discord to embed a video or GIF.
Other blocks just bounce to are.na.</p>
</body></html>"""
    respond("200 OK", {"Content-Type": "text/html; charset=utf-8"}, body)


def main():
    query = parse_qs(os.environ.get("QUERY_STRING", ""), keep_blank_values=True)
    block_id = get_block_id(query)
    if not block_id:
        usage_page()
        return

    ua = (os.environ.get("HTTP_USER_AGENT") or "").lower()
    raw = query.get("raw") == ["1"]
    if not (raw or any(bot in ua for bot in BOT_UA)):
        redirect(PAGE.format(block_id))
        return

    block = fetch_block(block_id)
    if block and block.get("visibility") == "public":
        att = block.get("attachment") or {}
        image = block.get("image") or {}
        src = att.get("url") or ""
        image_src = image.get("src") or ""
        ctype = mime_type(att)
        gif = video = ""
        if src and ctype.startswith("video/"):
            video = src
        elif src and is_gif(att, src):
            gif = src
        elif image_src and is_gif(image, image_src):
            gif = image_src
        if gif or video:
            embed_page(
                block_id, block, gif=gif, video=video, ctype=ctype,
                discord=raw or "discordbot" in ua,
                force_video=query.get("view") == ["video"],
            )
            return

    redirect(PAGE.format(block_id))


if __name__ == "__main__":
    main()
