# Music-driven video: acquisition, edit language and scope

Scope: a brief with a song as the master audio, including story-driven cuts and motion treatments.
For generated/animated visuals, hand off to `visual-production-pipeline` →
`references/ai-video-generation.md`; this file covers the image-first and assembly path.

## Read the whole brief before choosing a pipeline
- A forwarded conversation is a requirements document, not background colour. Extract every
  instruction — animation style, story changes, the exact final shot, and edits to the soundtrack —
  before picking tools. A clean render that ignores those instructions is a failed deliverable.
- When the user asks for the song as well as the video, deliver the clean audio file separately in
  the same reply (`MEDIA:` on its own line). Do not make them extract it from the video.
- When challenged with "is this the best you can do?", answer with a named gap and the concrete
  fix in the same turn, then verify the fix visually. Reassurance without a change is not an answer.

## Audio acquisition and mixing
- Check `yt-dlp --version` before trying client or cookie workarounds: a distro install can be
  months old and get HTTP 403 on every media URL. Install current stable in an isolated venv
  (`python3 -m venv ... && pip install -U yt-dlp`), then a plain `-f 140` download works.
- Convert the track to 48 kHz stereo PCM WAV before `render_engine`: `audio_dsp.read_wav_stereo`
  cannot decode m4a. Set `board.audio = {"music_wav": "song.wav", "music_level": 0.5,
  "pad": false}` and normalise the master to -14 LUFS in the render filter chain.
- With no VO stems the song at `music_level` 0.5 is the master; `qc_gate` still passes when there
  is no silence and loudness is correct.

## Asset acquisition
- `fetch_scene_assets.py` with long natural-language beat queries can return zero candidates and
  burn its whole timeout. Use short one/two-word `fetch_assets.py --query <short> --source commons`
  passes instead — the manifest merge is additive — then hand-curate plates by exact filename.
- `relevance_gate` compares each plate's manifest `query` to the beat's `visual.query`. Keep them
  aligned or the gate fails on visually correct plates.
- Keyword search returns false positives (book scans, satellite false-colour images, unrelated
  statues). Inspect `--thumbnails` output before a long render.

## Visual language
- `fit: backdrop_blur` turns portrait/scan sources into white-bordered slide cards inside a blurred
  backdrop. Use `fit: cover` for full-bleed cinema frames.
- `orb_pulse` draws a specular highlight and reads as a UI button, not a halo. Avoid it for
  cinematic work; large `dot_field`/`orbit_ring` overlays read as confetti — shrink them or omit.
- Force boxless captions (`bg_color: "none"`, `bg_alpha: 0.0`, `stroke_color: "#05070C"`); preset
  defaults can add an opaque pill.
- Two plates per beat with a staggered `start_sec` (~0.42 of the beat) and separate fades removes
  the static-hold feel; vary easing and `pan_x`/`pan_y` across beats.
- `style_lint` `long_hold` is inherent for a multi-minute music video — its beat budget assumes
  short-form essays. Structural gates (validator, relevance, monetization, QC) are the ones that
  must pass; do not trade the edit for a perfect advisory score.
- `render_engine --thumbnails` captures the *last* frame of a scene, so it shows the secondary
  plate. Check both plates when the ending depends on a specific image.

## Assembly with generated stills
- In `ffmpeg` `zoompan`, the `t` variable is invalid inside `x`/`y`; use the output-frame index
  `on` (e.g. `x='iw/2-(iw/zoom/2)+(on/N)*120'`). A bad expression fails late in a long encode.
- Generate each segment with `-loop 1 -i <still>` and `zoompan=d=<frames>:s=1280x720:fps=24`,
  bake `fade` in/out per segment, then concatenate and mux the song with `loudnorm`.
- Camera motion over generated stills is *not* generative animation. State exactly which beats are
  animated and which are moving stills; do not describe a montage as an AI music video.

## Performance
- 1080p 2x supersampled with two plates/beat at `quality final` runs ~1.7 fps on an Intel N150
  (~62 min for 232 s). Use `systemd-run --user --unit=<name> --collect` and tail the log.
