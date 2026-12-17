# fxarena

fxtwitter for are.na videos and animated GIFs. It gives Discord a playable
preview for videos and uses the original animated file for GIFs.

## Install

Drop `fxarena.py` in `~/public_html/cgi-bin/` (tilde.club format) and
`chmod +x` it. Needs python3, no dependencies. If your host only runs `.cgi`
files, configure `.py` as CGI or create a `fxarena.cgi` symlink to
`fxarena.py` in the CGI directory (if the host follows CGI symlinks).

## Use

Swap the are.na block URL for the fxarena one and paste it in Discord:

```
https://tilde.club/~you/cgi-bin/fxarena.py/block/12345678
https://tilde.club/~you/cgi-bin/fxarena.py/12345678
https://tilde.club/~you/cgi-bin/fxarena.py?12345678
https://tilde.club/~you/cgi-bin/fxarena.py?id=12345678
https://tilde.club/~you/cgi-bin/fxarena.py?url=https://www.are.na/block/12345678
```

Discord gets the original GIF as `og:image`. Videos without a description
use the inline player. If a video has a description, a Discord component
embed puts the text above the player and falls back to a description card
if components are unavailable. Add `?view=video` (or `&view=video`) to force
the player-only preview, which hides the description in Discord.

Humans get a 302 to the block. Add `?raw=1` to inspect the embed markup.
Unsupported blocks and private or missing blocks redirect to are.na as well.

## Notes

- No API token needed: block metadata comes from are.na's public v3 API.
- Discord caches previews. Add a fresh query parameter such as `?v=2` to a
  block path when sharing a link after updating the CGI, for example
  `fxarena.py/block/12345678?v=2`. A bare all-digit query string is also a
  block ID, while key/value parameters like `?v=2` are not.
- Run `python3 -m unittest -v` for the offline tests.

## Slop disclaimer

This repo is AI-generated slop, written by an AI assistant at the account owner's request. It was tested against the live are.na API, but not against a real Discord unfurl. It works as far as that goes, but read the code before you trust it. It's short.
