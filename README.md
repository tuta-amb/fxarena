# fxarena

fxtwitter for are.na videos and animated GIFs. It gives Discord a playable
preview for videos and uses the original animated file for GIFs.

## Install

Drop `fxarena.cgi` in `~/public_html/cgi-bin/` (tilde.club format) and
`chmod +x` it. Needs python3, no dependencies.

## Use

Swap the are.na block URL for the fxarena one and paste it in Discord:

```
https://tilde.club/~you/cgi-bin/fxarena.cgi/block/12345678
https://tilde.club/~you/cgi-bin/fxarena.cgi/12345678
https://tilde.club/~you/cgi-bin/fxarena.cgi?id=12345678
https://tilde.club/~you/cgi-bin/fxarena.cgi?url=https://www.are.na/block/12345678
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
- Discord caches previews. Add a fresh query parameter such as `?v=2` when
  sharing a link after updating the CGI.
- Run `python3 -m unittest -v` for the offline tests.

## Slop disclaimer

This repo is AI-generated slop, written by an AI assistant at the account owner's request. It was tested against the live are.na API, but not against a real Discord unfurl. It works as far as that goes, but read the code before you trust it. It's short.
