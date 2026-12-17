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
from unittest.mock import patch


class Meta(HTMLParser):
    def __init__(self, document):
        super().__init__()
        self.tags = {}
        self.feed(document)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == 'meta' and 'content' in attrs:
            self.tags[attrs.get('property') or attrs.get('name')] = attrs['content']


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

    def render(self, block=None, ua='Discordbot/2.0', query='', path='/block/12345678'):
        output = io.StringIO()
        with patch.dict(os.environ, PATH_INFO=path, QUERY_STRING=query, HTTP_USER_AGENT=ua), \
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
        self.assertEqual(body.count('</script>'), 1)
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

    def test_missing_private_and_non_gif_blocks_redirect(self):
        png = copy.deepcopy(self.gif)
        png['image'].update(content_type='image/png', src='https://cdn.example/still.png')
        for block in (None, png, dict(self.gif, visibility='private')):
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
