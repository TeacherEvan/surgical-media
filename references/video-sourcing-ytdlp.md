# Gathering real footage & interviews with yt-dlp

`yt-dlp` is installed at `/usr/bin/yt-dlp` (run it from the terminal tool). Use it
to pull **real interviews, press conferences, official statements and b-roll**
into the project so the video shows the actual people and events — not only
still photos.

## Basic usage

```
# one clip at 1080p, merged to mp4
yt-dlp -f "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[height<=1080]" \
  --merge-output-format mp4 \
  -o "clips/%(uploader).40s - %(title).70s [%(id)s].%(ext)s" "URL"

# a time range only (needs ffmpeg)
yt-dlp --download-sections "*00:01:30-00:02:15" -f "bv*[height<=1080]+ba" URL

# audio only (for transcription / soundbites)
yt-dlp -x --audio-format wav -o "clips/%(title).70s.%(ext)s" URL

# subtitles for a transcript
yt-dlp --write-auto-subs --sub-langs en --skip-download -o "clips/%(id)s" URL

# search without a URL (top 5 results for a query)
yt-dlp "ytsearch5:<query>" --print "%(id)s %(title)s %(duration_string)s"
```

Always run with a short timeout (network stalls happen) and check what landed
with `ffprobe`.

## Where the footage goes

1. Pull the clip into `clips/` inside the project dir; record
   `clips.json` — URL, channel, title, upload date, licence/usage note.
2. Trim to the quoted moment with ffmpeg (`-ss … -to …`), keep the original file
   for reference.
3. Wire it into the storyboard: a `clip_plate` element (requires a custom
   compositor per `references/gameplay-footage.md`; stock `render_engine.py`
   has no video element) or extract stills into `assets/` and list them in the
   manifest — a still needs the same attribution as a photo.
4. Credit the channel / video in `CREDITS.md` (and the description), e.g.
   `Source video: <channel> — <title> (URL)`.

## Licence and tone guardrails

- Prefer official channels (government, company, broadcaster) and material you
  may reuse; for commentary/analysis, quote briefly and credit — never
  re-upload an entire third-party video as your own content.
- Verify the clip is the right person/event (watch a frame or two after
  download; check title + channel + date).
- Do not fabricate quotes; the on-screen caption text must match the clip audio.
- Keep downloaded footage out of git (it is large); it lives in the project dir.

## What "dialogue ↔ image" means for clips

When narration says "the minister said …", cut to that minister's clip (or
photo) at that word. The manifest/sync rules apply the same way: name the
entity in the scene's `visual.query` and pin the plate/clip for that scene.
