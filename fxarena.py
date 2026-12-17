#!/usr/bin/env python3
"""
fxarena.py - rich link previews for public Are.na blocks.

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
from html.parser import HTMLParser
from urllib.parse import parse_qs, quote, urlencode, urlsplit
from xml.etree import ElementTree

API = "https://api.are.na/v3/blocks/{}"
PAGE = "https://www.are.na/block/{}"
PROVIDER = "Are.na"
PROVIDER_URL = "https://www.are.na/"
VIDEO_TYPES = {"video/mp4", "video/webm", "video/quicktime"}
EMBED_CACHE = "public, max-age=3600"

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
        headers={"User-Agent": "fxarena/2.0 (embed proxy)", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            block = json.load(r)
            return block if isinstance(block, dict) else None
    except (urllib.error.URLError, ValueError, TimeoutError):
        return None


def obj(value):
    return value if isinstance(value, dict) else {}


def text(value):
    if not isinstance(value, str):
        return ''
    value = value.replace('\r\n', '\n').replace('\r', '\n')
    return re.sub(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]', '', value).strip()


def one_line(value):
    return ' '.join(text(value).split())


def web_url(value):
    if not isinstance(value, str) or re.search(r'[\s\\<>\x00-\x1f\x7f]', value):
        return ''
    try:
        parts = urlsplit(value)
        if parts.scheme in {'http', 'https'} and parts.hostname and '@' not in parts.netloc:
            return value
    except ValueError:
        pass
    return ''


def absolute_endpoint(page, **params):
    """Build an absolute same-CGI route without trusting forwarded host headers."""
    host = os.environ.get('HTTP_HOST') or os.environ.get('SERVER_NAME', '')
    script = os.environ.get('SCRIPT_NAME', '')
    if not script.startswith('/') or script.startswith('//') or not re.fullmatch(
        r'(?:[A-Za-z0-9.-]+|\[[0-9A-Fa-f:]+\])(?::[0-9]{1,5})?', host
    ):
        return ''
    secure = os.environ.get('HTTPS', '').lower() in {'on', '1'}
    scheme = 'http' if not secure and os.environ.get('REQUEST_SCHEME') == 'http' else 'https'
    return f'{scheme}://{host}{quote(script, safe="/~%")}?{urlencode(dict(params, url=page))}'


def mime_type(item):
    return text(item.get('content_type')).partition(';')[0].strip().lower()


def is_gif(item, url):
    mime = mime_type(item)
    return mime == 'image/gif' or (
        mime in {'', 'application/octet-stream'} and urlsplit(url).path.lower().endswith('.gif')
    )


def dimensions(image):
    values = (image.get('width'), image.get('height'))
    return values if all(type(value) is int and value > 0 for value in values) else None


def image_variant(image, *names):
    for name in names:
        variant = obj(image.get(name)) if name else image
        if web_url(variant.get('src')):
            return variant
    return {}


class Block:
    """Normalize only the metadata we expose; do not relay upstream embed HTML."""

    def __init__(self, block_id, data):
        self.page = PAGE.format(block_id)
        self.kind = text(data.get('type')).lower()
        self.title = one_line(data.get('title')) or 'Untitled'
        self.upload_date = text(data.get('created_at'))
        user = obj(data.get('user'))
        self.author = one_line(user.get('name'))
        slug = text(user.get('slug'))
        self.author_url = PROVIDER_URL + quote(slug, safe='') if self.author and slug else ''
        self.description = obj(data.get('description'))
        self.plain = text(self.description.get('plain'))
        self.content = obj(data.get('content')) if self.kind == 'text' else {}
        source = obj(data.get('source'))
        self.source_url = web_url(source.get('url'))
        self.source_title = one_line(source.get('title')) or self.source_url
        att = obj(data.get('attachment')) if self.kind != 'text' else {}
        image = obj(data.get('image')) if self.kind != 'text' else {}
        embed = obj(data.get('embed')) if self.kind != 'text' else {}
        src, original = web_url(att.get('url')), web_url(image.get('src'))
        self.video_type = mime_type(att)
        self.video = src if self.video_type in VIDEO_TYPES else ''
        gif = ''
        if src and is_gif(att, src):
            gif = src
        elif original and is_gif(image, original):
            gif = original
        self.alt = one_line(image.get('alt_text'))
        self.preview = image_variant(image, 'large', 'medium', 'small', '') if self.video else image_variant(
            image, '', 'large', 'medium', 'small'
        )
        if gif and gif != original:
            self.preview = {'src': gif, 'content_type': 'image/gif'}
        elif not self.preview and web_url(embed.get('thumbnail_url')):
            self.preview = {'src': embed['thumbnail_url']}
        self.thumb = web_url(self.preview.get('src'))
        self.image_type = 'image/gif' if gif else mime_type(self.preview)
        self.gif = bool(gif)
        # Resizing an animated GIF could flatten it to a single frame.
        self.variants = [self.preview] if self.gif or not self.thumb else [self.preview] + [
            variant for name in ('large', 'medium', 'small', '')
            if (variant := image_variant(image, name)) and variant != self.preview
        ]

    def card_title(self, author_field=False):
        return self.title if author_field or not self.author else f'{self.title} · {self.author}'


def escape_md(value):
    return re.sub(r'([\\`*_{}\[\]()#+.!|>~<>-])', r'\\\1', value)


def markdown(field):
    return text(field.get('markdown')) or escape_md(text(field.get('plain')))


def json_script(data):
    return json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('<', '\\u003c')


def component_embed(block):
    title = escape_md(block.title[:200])
    heading = f'-# {PROVIDER}\n**[{title}]({block.page})**'
    if block.author:
        heading += '\n' + escape_md(block.author[:120])
    source = ''
    if block.source_url and len(block.source_url) <= 2048:
        source = f'From: [{escape_md(block.source_title[:160])}](<{block.source_url}>)'
    media = block.video or block.thumb
    display = {'type': 10, 'content': ''}
    components = [display]
    if media and len(media) <= 2048:
        item = {'media': {'url': media}}
        if block.alt and not block.video:
            item['description'] = block.alt[:256]
        components.append({'type': 12, 'items': [item]})
    data = {'component': {'type': 17, 'components': components}}
    desc, content = markdown(block.description), markdown(block.content)

    def payload():
        display['content'] = '\n'.join(filter(None, (heading, desc, content, source)))
        return json_script(data)

    def excerpt(value, length):
        if len(value) <= length:
            return value
        return value[:length].rstrip().rstrip('\\') + '…' if length else ''

    # Budget UTF-8 bytes after script escaping. Keep the source and gallery while
    # clipping long text, with both description and block body getting room.
    def size(value):
        return len(value.encode('utf-8'))
    original_desc, original_content = desc, content
    desc = content = ''
    if size(payload()) > 3000 and len(components) > 1:
        item.pop('description', None)
    if size(payload()) > 3000:
        source = ''
    if size(payload()) > 3000:
        components[1:] = []
    lo, hi = 0, min(3000, max(len(original_desc), len(original_content)))
    result = payload()
    while lo <= hi:
        mid = (lo + hi) // 2
        desc, content = excerpt(original_desc, mid), excerpt(original_content, mid)
        candidate = payload()
        if size(candidate) <= 3000:
            result = candidate
            lo = mid + 1
        else:
            hi = mid - 1
    return f'<script id="discord:component-embed" type="application/json">{result}</script>'


def fitted_size(size, maxwidth, maxheight):
    width, height = size
    scale = min(1, maxwidth / width if maxwidth else 1, maxheight / height if maxheight else 1)
    return max(1, int(width * scale)), max(1, int(height * scale))


def video_tag(block, width, height):
    poster = f' poster="{html.escape(block.thumb, quote=True)}"' if block.thumb else ''
    return (f'<video controls="controls" playsinline="playsinline" preload="none"'
            f' width="{width}" height="{height}"{poster}>'
            f'<source src="{html.escape(block.video, quote=True)}" type="{block.video_type}" /></video>')


class SafeMarkdownHTML(HTMLParser):
    """Keep only formatting tags from Are.na's rendered Markdown, never attributes other than safe links."""
    TAGS = {'p', 'br', 'strong', 'em', 'b', 'i', 's', 'del', 'blockquote', 'ol', 'ul', 'li',
            'pre', 'code', 'hr', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'a'}
    VOID = {'br', 'hr'}

    def __init__(self, rendered):
        super().__init__()
        self.parts = []
        self.stack = []
        self.feed(rendered)
        self.close()
        self.parts.extend(f'</{tag}>' for tag in reversed(self.stack))

    def handle_starttag(self, tag, attrs):
        if tag not in self.TAGS:
            return
        if tag in self.VOID:
            self.parts.append(f'<{tag} />')
            return
        attrs = dict(attrs)
        href = web_url(attrs.get('href')) if tag == 'a' else ''
        attr = f' href="{html.escape(href, quote=True)}"' if href else ''
        self.parts.append(f'<{tag}{attr}>')
        self.stack.append(tag)

    def handle_endtag(self, tag):
        if tag in self.stack:
            while self.stack:
                current = self.stack.pop()
                self.parts.append(f'</{current}>')
                if current == tag:
                    break

    def handle_data(self, data):
        self.parts.append(html.escape(data))


def rich_text(field):
    rendered = text(field.get('html'))
    if rendered:
        return ''.join(SafeMarkdownHTML(rendered).parts)
    return html.escape(text(field.get('plain')) or text(field.get('markdown'))).replace('\n', '<br />')


def oembed_data(block, maxwidth, maxheight):
    result = {'version': '1.0', 'type': 'link', 'title': block.title,
              'provider_name': PROVIDER, 'provider_url': PROVIDER_URL, 'cache_age': 3600}
    if block.author:
        result['author_name'] = block.author
        if block.author_url:
            result['author_url'] = block.author_url
    if block.plain:
        result['description'] = block.plain  # optional extension; not used by Discord
    # The URL must point at an actual image of the advertised size. Never claim
    # a resized size for the original, or use a still thumbnail for a GIF.
    for variant in block.variants:
        size = dimensions(variant)
        if size and fitted_size(size, maxwidth, maxheight) == size:
            result.update(thumbnail_url=variant['src'], thumbnail_width=size[0], thumbnail_height=size[1])
            if block.kind == 'image' or block.gif:
                result.update(type='photo', url=variant['src'], width=size[0], height=size[1])
            break
    if block.video:
        width, height = fitted_size(dimensions(block.preview) or (640, 360), maxwidth or 640, maxheight)
        result.update(type='video', width=width, height=height, html=video_tag(block, width, height))
    elif block.kind == 'text' and markdown(block.content):
        width, height = min(640, maxwidth or 640), min(360, maxheight or 360)
        source = (f'<p>From: <a href="{html.escape(block.source_url, quote=True)}">'
                  f'{html.escape(block.source_title)}</a></p>') if block.source_url else ''
        markup = (f'<div style="box-sizing:border-box;width:{width}px;height:{height}px;overflow:auto">'
                  f'{rich_text(block.description)}{rich_text(block.content)}{source}</div>')
        result.update(type='rich', width=width, height=height, html=markup)
    return result


def reply_oembed(block, query):
    def limit(key):
        value = query.get(key, [''])[0]
        return int(value) if re.fullmatch(r'[1-9][0-9]{0,8}', value) else None

    fmt = query.get('format', ['json'])[0]
    if fmt not in {'json', 'xml'}:
        not_found('501 Not Implemented')
        return
    data = oembed_data(block, limit('maxwidth'), limit('maxheight'))
    if fmt == 'xml':
        root = ElementTree.Element('oembed')
        for key, value in data.items():
            ElementTree.SubElement(root, key).text = str(value)
        body = ElementTree.tostring(root, encoding='unicode')
        ctype = 'text/xml'
    else:
        body = json.dumps(data, ensure_ascii=False)
        ctype = 'application/json'
    respond('200 OK', {'Content-Type': f'{ctype}; charset=utf-8', 'Cache-Control': EMBED_CACHE,
                       'X-Content-Type-Options': 'nosniff'}, body)


def reply_player(block):
    if not block.video:
        not_found()
        return
    width, height = dimensions(block.preview) or (640, 360)
    body = ('<!doctype html><html lang="en"><head><meta charset="utf-8">'
            f'<title>{html.escape(block.title)}</title><style>html,body{{margin:0;background:#000;'
            'height:100%}video{width:100%;height:100%;display:block}</style></head><body>'
            f'{video_tag(block, width, height)}</body></html>')
    respond('200 OK', {'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': EMBED_CACHE}, body)


def structured_data(block, inline):
    kind = 'VideoObject' if block.video else 'ImageObject' if block.kind == 'image' or block.gif else 'CreativeWork'
    data = {'@context': 'https://schema.org', '@type': kind, 'name': block.title, 'url': block.page,
            'publisher': {'@type': 'Organization', 'name': PROVIDER, 'url': PROVIDER_URL}}
    if block.author:
        data['author'] = {'@type': 'Person', 'name': block.author}
        if block.author_url:
            data['author']['url'] = block.author_url
    if block.plain:
        data['description'] = block.plain
    if block.thumb:
        data['thumbnailUrl'] = block.thumb
        if kind == 'ImageObject':
            data['contentUrl'] = block.thumb
        else:
            data['image'] = block.thumb
    if block.video:
        data['contentUrl'] = block.video
        # Discord reads embedUrl as a video candidate. Do not let JSON-LD
        # accidentally switch a description-card fallback back to the player.
        if inline:
            player = absolute_endpoint(block.page, player=1)
            if player:
                data['embedUrl'] = player
        if block.upload_date:
            data['uploadDate'] = block.upload_date
    if block.source_url:
        data['isBasedOn'] = {'@type': 'CreativeWork', 'name': block.source_title, 'url': block.source_url}
    return f'<script type="application/ld+json">{json_script(data)}</script>'


def embed_page(block, *, discord=False, force_video=False):
    def attr(value):
        return html.escape(str(value), quote=True)

    def meta(key, value):
        label = 'name' if key.startswith('twitter:') else 'property'
        return f'<meta {label}="{key}" content="{attr(value)}">'

    # The default video path preserves Discord's old inline player when there
    # is no description/source, and lets people opt out of richer cards.
    has_caption = bool(block.plain or markdown(block.description) or block.source_url)
    inline = bool(block.video and (force_video or not (discord and has_caption)))
    oembed = absolute_endpoint(block.page, oembed=1, format='json')
    tags = [
        '<meta charset="utf-8">',
        f'<title>{html.escape(block.title)} | {PROVIDER}</title>',
        meta('og:type', 'video.other' if inline else 'website'),
        meta('og:site_name', PROVIDER),
        meta('og:title', block.card_title(author_field=bool(discord and oembed))),
        meta('og:url', block.page),
        meta('twitter:card', 'player' if inline else 'summary_large_image' if block.thumb else 'summary'),
        meta('twitter:title', block.card_title()),
    ]
    if block.plain:
        tags.extend([meta('og:description', block.plain), meta('twitter:description', block.plain)])
    if inline:
        player = absolute_endpoint(block.page, player=1)
        tags.extend([meta('og:video', block.video), meta('og:video:type', block.video_type),
                     meta('twitter:player', player if player.startswith('https://') else block.video),
                     meta('twitter:player:stream', block.video),
                     meta('twitter:player:stream:content_type', block.video_type)])
        if block.video.startswith('https://'):
            tags.append(meta('og:video:secure_url', block.video))
        width, height = fitted_size(dimensions(block.preview) or (640, 360), 640, None)
        tags.extend([meta('twitter:player:width', width), meta('twitter:player:height', height)])
    elif discord:
        tags.append(component_embed(block))
    if block.thumb:
        tags.extend([meta('og:image', block.thumb), meta('twitter:image', block.thumb)])
        if block.image_type.startswith('image/'):
            tags.append(meta('og:image:type', block.image_type))
        if (size := dimensions(block.preview)):
            tags.extend([meta('og:image:width', size[0]), meta('og:image:height', size[1])])
        if block.alt:
            tags.extend([meta('og:image:alt', block.alt), meta('twitter:image:alt', block.alt)])
    if oembed:
        xml = absolute_endpoint(block.page, oembed=1, format='xml')
        tags.extend([
            f'<link rel="alternate" type="application/json+oembed" href="{attr(oembed)}" title="{PROVIDER}">',
            f'<link rel="alternate" type="text/xml+oembed" href="{attr(xml)}" title="{PROVIDER}">',
        ])
    tags.append(structured_data(block, inline))
    body = ('<!doctype html>\n<html lang="en"><head>\n' + '\n'.join(tags) +
            f'\n</head><body><a href="{attr(block.page)}">View on {PROVIDER}</a></body></html>')
    respond('200 OK', {'Content-Type': 'text/html; charset=utf-8', 'Cache-Control': EMBED_CACHE,
                       'Vary': 'User-Agent'}, body)


def not_found(status='404 Not Found'):
    respond(status, {'Content-Type': 'text/plain; charset=utf-8', 'Cache-Control': 'no-store'}, status + '\n')


def usage_page():
    body = '''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>fxarena</title></head>
<body>
<h1>fxarena</h1>
<p>Rich previews for public Are.na blocks. Give it a block:</p>
<ul>
  <li><code>fxarena.py/block/12345678</code></li>
  <li><code>fxarena.py?12345678</code></li>
  <li><code>fxarena.py?id=12345678</code></li>
  <li><code>fxarena.py?url=https://www.are.na/block/12345678</code></li>
</ul>
<p>Paste the fxarena URL into a chat to share a preview.</p>
</body></html>'''
    respond('200 OK', {'Content-Type': 'text/html; charset=utf-8'}, body)


def main():
    query = parse_qs(os.environ.get('QUERY_STRING', ''), keep_blank_values=True)
    oembed = query.get('oembed') == ['1']
    player = query.get('player') == ['1']
    block_id = get_block_id(query)
    if not block_id:
        not_found() if oembed or player else usage_page()
        return

    ua = (os.environ.get('HTTP_USER_AGENT') or '').lower()
    raw = query.get('raw') == ['1']
    if not (raw or oembed or player or any(bot in ua for bot in BOT_UA)):
        redirect(PAGE.format(block_id))
        return

    data = fetch_block(block_id)
    if not data or data.get('visibility') != 'public':
        not_found() if oembed or player else redirect(PAGE.format(block_id))
        return
    block = Block(block_id, data)
    if oembed:
        reply_oembed(block, query)
    elif player:
        reply_player(block)
    else:
        embed_page(block, discord=raw or 'discordbot' in ua, force_video=query.get('view') == ['video'])


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    main()
