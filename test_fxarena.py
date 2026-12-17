import copy
import io
import json
import os
import re
import runpy
import unittest
from contextlib import redirect_stdout
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit
from xml.etree import ElementTree
from unittest.mock import patch


class Meta(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.tags = {}
        self.links = {}
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'meta' and 'content' in attrs:
            self.tags[attrs.get('property') or attrs.get('name')] = attrs['content']
        if tag == 'link' and 'href' in attrs:
            self.links[attrs.get('type')] = attrs['href']


class TestFxArena(unittest.TestCase):
    gif_url = 'https://cdn.example/original.GIF?version=2&raw=true'
    mp4_url = 'https://cdn.example/file.mp4'
    gif = {'visibility': 'public', 'title': 'Animation', 'image': {
        'content_type': 'image/gif', 'src': gif_url, 'width': 395, 'height': 498,
        'large': {'src': 'https://cdn.example/still.webp'},
    }}
    video = {'visibility': 'public', 'title': 'Clip', 'attachment': {
        'url': mp4_url, 'content_type': 'video/mp4',
    }, 'image': {'large': {'src': 'https://cdn.example/poster.png', 'width': 720, 'height': 720}}}

    def setUp(self):
        self.cgi = runpy.run_path(str(Path(__file__).with_name('fxarena.py')))
        self.main = self.cgi['main']

    def render(self, block=None, ua='Discordbot/2.0', query='', path='/block/12345678', **environ):
        output = io.StringIO()
        with patch.dict(os.environ, dict({'SCRIPT_NAME': '/~tester/cgi-bin/fxarena.py',
                                         'HTTP_HOST': 'preview.example', 'HTTPS': 'on'},
                                        PATH_INFO=path, QUERY_STRING=query, HTTP_USER_AGENT=ua, **environ)), \
                patch.dict(self.main.__globals__, fetch_block=lambda _: block), redirect_stdout(output):
            self.main()
        status, body = output.getvalue().split('\r\n\r\n', 1)
        return status, body, Meta(body).tags

    def component(self, body):
        payload = re.search(r'<script id="discord:component-embed" type="application/json">(.*?)</script>', body)[1]
        self.assertLessEqual(len(payload.encode('utf-8')), 3000)
        return json.loads(payload)['component']['components']

    def test_gif_image_uses_animated_original(self):
        status, _, tags = self.render(self.gif)
        self.assertIn('200 OK', status)
        self.assertEqual(tags['og:image'], self.gif_url)
        self.assertEqual(tags['og:image:type'], 'image/gif')
        self.assertEqual(tags['og:image:height'], '498')
        self.assertEqual(tags['twitter:card'], 'summary_large_image')
        self.assertNotIn('og:video', tags)

    def test_generic_gif_attachment_uses_url_suffix_not_still_poster(self):
        block = {'visibility': 'public', 'image': {'src': 'https://cdn.example/still.png', 'width': 10},
                 'attachment': {'url': self.gif_url, 'content_type': 'application/octet-stream'}}
        _, _, tags = self.render(block)
        self.assertEqual(tags['og:image'], self.gif_url)
        self.assertNotIn('og:image:width', tags)

    def test_gif_description_uses_plain_text(self):
        block = dict(self.gif, description={'plain': 'Caption & "<safe>"', 'markdown': 'wrong'})
        _, _, tags = self.render(block)
        self.assertEqual(tags['og:description'], 'Caption & "<safe>"')
        self.assertEqual(tags['twitter:description'], 'Caption & "<safe>"')

    def test_video_player_kept_if_no_description(self):
        _, _, tags = self.render(self.video)
        self.assertEqual(tags['og:video'], self.mp4_url)
        self.assertEqual(tags['og:image'], 'https://cdn.example/poster.png')
        self.assertEqual(tags['twitter:card'], 'player')

    def test_video_description_and_gallery(self):
        block = dict(self.video, description={'plain': 'First line\nSecond line'})
        _, body, tags = self.render(block)
        self.assertEqual(tags['og:description'], 'First line\nSecond line')
        self.assertNotIn('og:video', tags)
        content, gallery = self.component(body)
        self.assertIn('First line\nSecond line', content['content'])
        self.assertEqual(gallery, {'type': 12, 'items': [{'media': {'url': self.mp4_url}}]})

    def test_component_escapes_script_delimiters_and_caps_size(self):
        block = dict(self.video, title='</script><script>',
                     description={'plain': '</script> ' * 1000})
        _, body, _ = self.render(block)
        self.assertEqual(body.count('</script>'), 2)
        content, _ = self.component(body)
        self.assertIn('script', content['content'])

    def test_force_video_and_other_crawlers_keep_player(self):
        block = dict(self.video, description={'plain': 'A caption'})
        for params in ({'query': 'view=video'}, {'ua': 'Slackbot'}):
            with self.subTest(**params):
                _, body, tags = self.render(block, **params)
                self.assertNotIn('discord:component-embed', body)
                self.assertEqual(tags['og:video'], self.mp4_url)

    def test_humans_redirect_and_raw_explicitly_shows_markup(self):
        status, _, _ = self.render(self.gif, ua='Mozilla/5.0', query='draw=1')
        self.assertIn('Location: https://www.are.na/block/12345678', status)
        self.assertIn('Vary: User-Agent', status)
        status, _, _ = self.render(self.gif, ua='Mozilla/5.0', query='raw=1')
        self.assertIn('200 OK', status)

    def test_missing_and_private_blocks_never_get_an_embed(self):
        for block in (None, dict(self.gif, visibility='private'), dict(self.gif, visibility='unlisted')):
            status, _, _ = self.render(block)
            self.assertIn('302 Found', status)

    def test_block_url_arguments(self):
        cases = (
            ('id=12345678', '', '12345678'),
            ('', '/12345678', '12345678'),
            ('', '/block/12345678', '12345678'),
            ('url=https%3A%2F%2Fwww.are.na%2Fblock%2F12345678', '', '12345678'),
            ('url=https%3A%2F%2Fwww.are.na%2Fchannel%2F234567%2Fchannel-2026%2Fblock%2F34567890', '', '34567890'),
            ('url=https%3A%2F%2Fwww.are.na%2Fchannel%2F246810%2Fmy-channel-2025%2Fblock%2F45678901', '', '45678901'),
            ('url=https%3A%2F%2Fwww.are.na%2Fchannel%2F234567%2Fchannel-2026%2Fblock%2F56789012%3Ftracking%3D987654', '', '56789012'),
        )
        for query, path, expected_id in cases:
            with self.subTest(query=query, path=path):
                status, _, tags = self.render(self.gif, query=query, path=path)
                self.assertIn('200 OK', status)
                self.assertEqual(tags['og:url'], f'https://www.are.na/block/{expected_id}')

        _, _, tags = self.render(self.gif, query='12345678', path='')
        self.assertEqual(tags['og:url'], 'https://www.are.na/block/12345678')

        for query in ('v=2', 'v=12345678'):
            with self.subTest(ignored_query=query):
                _, body, _ = self.render(query=query, path='')
                self.assertIn('<h1>fxarena</h1>', body)

        # An explicit id parameter remains a supported block-id form.
        _, _, tags = self.render(self.gif, query='id=87654321', path='')
        self.assertEqual(tags['og:url'], 'https://www.are.na/block/87654321')


    def test_uploaders_display_name_and_site_name_per_format(self):
        block = dict(self.gif, user={'name': 'Display Name', 'slug': 'account-slug'})
        _, body, tags = self.render(block, ua='Slackbot')
        self.assertEqual(tags['og:site_name'], 'Are.na')
        self.assertEqual(tags['og:title'], 'Animation · Display Name')
        self.assertEqual(tags['twitter:title'], tags['og:title'])
        schema = json.loads(re.search(r'<script type="application/ld\+json">(.*?)</script>', body)[1])
        self.assertEqual(schema['author']['name'], 'Display Name')
        _, body, tags = self.render(block)
        self.assertEqual(tags['og:title'], 'Animation')
        content, _ = self.component(body)
        self.assertIn('Are.na', content['content'])
        self.assertIn('Display Name', content['content'])
        self.assertNotIn('account-slug', content['content'])
        href = Meta(body).links['application/json+oembed']
        self.assertTrue(href.startswith('https://preview.example/~tester/cgi-bin/fxarena.py?'))
        _, body, _ = self.render(block, ua='', query=urlsplit(href).query, path='')
        data = json.loads(body)
        self.assertEqual(data['author_name'], 'Display Name')
        self.assertEqual(data['author_url'], 'https://www.are.na/account-slug')
        self.assertEqual(data['provider_name'], 'Are.na')
        self.assertEqual(data['type'], 'photo')
        self.assertEqual(data['url'], self.gif_url)

    def test_text_block_body_only_in_markdown_capable_formats(self):
        block = {'visibility': 'public', 'type': 'Text', 'title': '<s> Text',
                 'description': {'markdown': '**Description**\nsecond line', 'plain': 'Description\nsecond line',
                                 'html': '<p><strong>Description</strong><br />second line</p>'},
                 'content': {'markdown': '*Actual body*\nsecond paragraph',
                             'html': '<p><em>Actual body</em><br />second paragraph</p>'},
                 'image': {'src': 'https://cdn.example/no-image-for-text.png'},
                 'source': {'title': 'Source Title', 'url': 'https://example.com/page_(test)?a=1&b=2'}}
        _, body, tags = self.render(block)
        self.assertEqual(tags['og:description'], 'Description\nsecond line')
        self.assertEqual(tags['twitter:card'], 'summary')
        self.assertNotIn('og:image', tags)
        self.assertNotIn('Actual body', str(tags))
        content, = self.component(body)
        self.assertIn('**Description**\nsecond line\n*Actual body*\nsecond paragraph', content['content'])
        self.assertIn('From: [Source Title](<https://example.com/page_(test)?a=1&b=2>)', content['content'])
        xml_href = Meta(body).links['text/xml+oembed']
        _, body, _ = self.render(block, ua='', query=urlsplit(xml_href).query + '&maxwidth=120&maxheight=170')
        result = ElementTree.fromstring(body)
        self.assertEqual(result.findtext('type'), 'rich')
        self.assertEqual(result.findtext('width'), '120')
        self.assertEqual(result.findtext('height'), '170')
        self.assertIn('<em>Actual body</em>', result.findtext('html'))
        self.assertIn('From: <a href="https://example.com/page_(test)?a=1&amp;b=2">Source Title</a>',
                      result.findtext('html'))

    def test_static_image_and_other_previews(self):
        image = {'src': 'https://cdn.example/still.png', 'content_type': 'image/png',
                 'width': 800, 'height': 400, 'alt_text': 'Taken from below',
                 'small': {'src': 'https://cdn.example/small.webp', 'width': 200, 'height': 100}}
        for kind in ('Image', 'Link', 'Embed', 'Attachment', 'Pending', 'FutureType'):
            with self.subTest(kind=kind):
                block = {'visibility': 'public', 'type': kind, 'image': image,
                         'embed': {'html': '<iframe src="https://example.org/never-forward"></iframe>'}}
                status, body, tags = self.render(block)
                self.assertIn('200 OK', status)
                self.assertEqual(tags['og:image'], image['src'])
                self.assertEqual(tags['og:image:alt'], image['alt_text'])
                _, gallery = self.component(body)
                self.assertEqual(gallery['items'][0], {'media': {'url': image['src']},
                                                       'description': image['alt_text']})
                self.assertNotIn('never-forward', body)
                _, body, _ = self.render(block, ua='', query='oembed=1&maxwidth=300&maxheight=150')
                result = json.loads(body)
                self.assertEqual(result['type'], 'photo' if kind == 'Image' else 'link')
                self.assertEqual(result['thumbnail_url'], image['small']['src'])
                self.assertEqual(result['thumbnail_width'], 200)
                self.assertNotIn('never-forward', body)

    def test_external_embed_thumbnail_fallback_and_no_preview(self):
        block = {'visibility': 'public', 'type': 'Embed', 'title': 'Media',
                 'embed': {'thumbnail_url': 'https://example.org/thumb.webp', 'width': 800, 'height': 400}}
        _, body, tags = self.render(block)
        self.assertEqual(tags['og:image'], block['embed']['thumbnail_url'])
        self.assertNotIn('og:image:width', tags)  # Embed dimensions are not thumbnail dimensions.
        _, gallery = self.component(body)
        self.assertEqual(gallery['items'][0]['media']['url'], block['embed']['thumbnail_url'])
        _, body, tags = self.render(dict(block, embed=None))
        self.assertNotIn('og:image', tags)
        self.assertEqual(len(self.component(body)), 1)

    def test_no_inline_unsupported_video_and_no_gif_still(self):
        block = copy.deepcopy(self.video)
        block['attachment']['content_type'] = 'video/x-msvideo'
        _, body, tags = self.render(block)
        self.assertNotIn('og:video', tags)
        self.assertNotIn(self.mp4_url, body)
        _, body, _ = self.render(self.gif, query='oembed=1&maxheight=300')
        result = json.loads(body)
        self.assertEqual(result['type'], 'link')
        self.assertNotIn('thumbnail_url', result)

    def test_video_player_discovery_and_oembed(self):
        _, _, tags = self.render(self.video, ua='Twitterbot')
        self.assertIn('player=1', tags['twitter:player'])
        self.assertEqual(tags['twitter:player:stream'], self.mp4_url)
        status, body, _ = self.render(self.video, ua='', query=urlsplit(tags['twitter:player']).query)
        self.assertIn('200 OK', status)
        self.assertIn('<video ', body)
        self.assertIn(self.mp4_url, body)
        _, body, _ = self.render(self.video, ua='', query='oembed=1&maxheight=120')
        data = json.loads(body)
        self.assertEqual(data['type'], 'video')
        self.assertEqual(data['height'], 120)
        self.assertIn('<video ', data['html'])

    def test_payload_limits_preserve_gallery_source_and_both_text_sections(self):
        block = dict(self.video, description={'markdown': 'DESC 🤯' * 3000, 'plain': 'Description'},
                     source={'title': 'Source Title', 'url': 'https://example.com/original'})
        _, body, tags = self.render(block)
        content, gallery = self.component(body)
        self.assertIn('From: [Source Title](<https://example.com/original>)', content['content'])
        self.assertIn('DESC 🤯', content['content'])
        self.assertEqual(gallery['items'][0]['media']['url'], self.mp4_url)
        self.assertNotIn('og:video', tags)
        self.assertNotIn('embedUrl', body)
        block.update(type='Text', content={'markdown': 'BODY 🛠️' * 3000})
        _, body, _ = self.render(block)
        content, = self.component(body)
        self.assertIn('BODY 🛠️', content['content'])
        self.assertIn('DESC 🤯', content['content'])

    def test_oembed_does_not_allow_active_html_or_untrusted_route_parts(self):
        block = {'visibility': 'public', 'type': 'Text', 'title': '</script><img onerror="x">',
                 'content': {'markdown': 'Body', 'html': '<p onclick="evil()">keep <a href="javascript:x">bad</a>'
                    '<a href="https://example.com/path">good</a><iframe src="https://example.com/evil"></iframe>'
                    '<script>bad code</script></p>'},
                 'source': {'url': 'javascript:bad', 'title': 'malicious'}}
        _, body, _ = self.render(block, ua='', query='oembed=1')
        result = json.loads(body)
        self.assertIn('<a href="https://example.com/path">good</a>', result['html'])
        for token in ('onclick', 'javascript:', 'iframe', '<script>'):
            self.assertNotIn(token, result['html'])
        _, body, _ = self.render(block, HTTP_HOST='offsite.example/#')
        self.assertFalse(Meta(body).links)
        self.assertEqual(body.count('</script>'), 2)
        for query in ('oembed=1', 'player=1'):
            status, _, _ = self.render(dict(block, visibility='private'), query=query)
            self.assertIn('404 Not Found', status)
        status, _, _ = self.render(block, query='oembed=1&format=other')
        self.assertIn('501 Not Implemented', status)
