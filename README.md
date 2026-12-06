# fxarena

fxtwitter for are.na videos. are.na's own block pages don't give Discord a
playable embed for uploaded videos; this CGI does.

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

Discord (and Slack, Telegram, Twitter/X crawlers) get an OpenGraph page with
`og:video` pointing straight at the video file, so the video embeds inline.
Humans get a 302 to the real are.na block page. Add `?raw=1` to see the meta
page yourself.

Non-video blocks and private/missing blocks just bounce to are.na, which
handles them fine on its own.

## Notes

- Discord inline-plays mp4/webm; other formats (e.g. .mov) show as a link.
- Discord caches unfurls aggressively, so re-pasting can show a stale embed.
- No API token needed: block metadata comes from are.na's public v2 API.

## Slop disclaimer

This repo is AI-generated slop, written by an AI assistant at the account owner's request. It was tested against the live are.na API, but not against a real Discord unfurl. It works as far as that goes, but read the code before you trust it. It's short.
