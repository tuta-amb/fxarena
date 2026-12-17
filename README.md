# fxarena

Rich previews for public Are.na blocks. Paste an fxarena link in Discord or another chat app that unfurls links. Clicking it takes people to Are.na.

## Install

Drop `fxarena.py` in `~/public_html/cgi-bin/` (tilde.club format) and
`chmod +x` it. Needs Python 3, no dependencies. If your host only runs `.cgi`
files, configure `.py` as CGI or create a `fxarena.cgi` symlink to
`fxarena.py` in the CGI directory (if the host follows CGI symlinks).

## Use

```
https://tilde.club/~you/cgi-bin/fxarena.py/block/12345678
https://tilde.club/~you/cgi-bin/fxarena.py/12345678
https://tilde.club/~you/cgi-bin/fxarena.py?12345678
https://tilde.club/~you/cgi-bin/fxarena.py?id=12345678
https://tilde.club/~you/cgi-bin/fxarena.py?url=https://www.are.na/block/12345678
```

| Block | Preview |
| --- | --- |
| Text | Title and description in ordinary metadata; Markdown body in Discord components and rendered formatting in rich oEmbed. |
| Image / GIF | The image, including the original animated GIF rather than a still. |
| Link / Embed / Attachment | Are.na's preview image when available. Otherwise a text-only card. External players and HTML are not forwarded. |
| Uploaded MP4 / WebM / MOV | Inline video for Discord if there is no caption or source link. With either, a Discord component shows the text and the video together, with a still and description as the fallback. |
| Pending / other | Available metadata and a preview image if Are.na provides one. |

- Cards include the title, description (plain text or Markdown as appropriate), and uploader's display name. Discord's component shows the source as a `From:` link when provided.
- Open Graph and X/Twitter Cards are the fallback metadata. The page also publishes Schema.org JSON-LD and discovers both JSON and XML oEmbed. To query oEmbed directly, add `?oembed=1&format=json&url=https%3A%2F%2Fwww.are.na%2Fblock%2F12345678` to the script URL. XML and `maxwidth` / `maxheight` are supported. A photo falls back to a link if Are.na has no image variant within the requested size.
- Add `?view=video` (or `&view=video`) to force the Discord player-only preview. Discord's inline player needs a poster image; open the block directly if a player isn't shown.
- Regular browser requests redirect to Are.na. Use `?raw=1` on a block path to inspect the full preview markup. Private, unlisted, and missing blocks are not embedded. No Are.na token is needed.
- Discord caches previews. Use a fresh query parameter such as `?v=2` on a block path when sharing a link after updating the CGI. `?v=2` alone is not a block ID.
- Run `python3 -m unittest -v` for the offline tests.

## Slop disclaimer

This repo is AI-generated slop, written by an AI assistant at the account owner's request. The CGI was tested against the live Are.na API with the Discordbot user agent. An actual Discord chat unfurl and X/Twitter card rendering have not been tested.
