# From footage to frames

Contents: [setup](#setup) · [prepare the plate](#prepare-the-plate) · [quick path](#quick-path) · [compare](#inspect-a-reference-or-compare-a-rendered-edit) · [dialogue timing](#dialogue) · [direction file](#separate-the-timing-from-the-art-direction) · [layouts](#compositing-type) · [cutouts](#cutting-out-the-speaker) · [stream captions](#flowing-silhouette-captions) · [sound](#sound-and-final-check)

## Setup

Set `S` to this skill's `scripts` folder, in every shell call, because variables do not persist between calls. Keep project files in `work/`, never inside the skill. Python 3.10+, ffmpeg and ffprobe are required.

```bash
S="<this skill's folder>/scripts"; mkdir -p work
python3 -c "import cv2, numpy, PIL, fontTools, mediapipe, faster_whisper" || pip install opencv-contrib-python-headless numpy pillow fonttools mediapipe faster-whisper
```

Add `--break-system-packages` if pip asks for it. mediapipe is only for cutouts and faster-whisper only for transcription, so skip either when unused.

## Prepare the plate

The scripts need constant frame rate, even dimensions and SDR color. Phone footage is often variable rate and HDR. Check, then normalize once and use that file for everything.

```bash
ffprobe -v error -select_streams v:0 -show_entries stream=width,height,r_frame_rate,avg_frame_rate,color_space,color_transfer -of default=nw=1 input.mov
# SDR
ffmpeg -i input.mov -vf "fps=30,scale=trunc(iw/2)*2:trunc(ih/2)*2" -c:v libx264 -crf 14 -pix_fmt yuv420p -c:a aac -b:a 192k work/cut.mp4
# HDR (color_transfer is arib-std-b67 or smpte2084)
ffmpeg -i input.mov -vf "fps=30,zscale=t=linear:npl=203,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,scale=trunc(iw/2)*2:trunc(ih/2)*2,format=yuv420p" -colorspace bt709 -color_primaries bt709 -color_trc bt709 -c:v libx264 -crf 14 -c:a aac -b:a 192k work/cut.mp4
```

Use the rate closest to the source (24, 25, 30, 30000/1001) and pass the same value to the planner.

## Quick path

```bash
python3 "$S/pace.py" transcribe work/cut.mp4 work/words.json --language en --model small.en --download
# correct work/words.json, then write work/direction.json
python3 "$S/pace.py" plan work/words.json work/cues.json --fps 30 --mode impact --direction work/direction.json
python3 "$S/matte.py" make work/cut.mp4 work/matte.mp4
python3 "$S/compose.py" work/cut.mp4 work/cues.json work/stills.jpg --matte work/matte.mp4 --stills auto
# look at work/stills.jpg, fix the plan, repeat, then render
python3 "$S/compose.py" work/cut.mp4 work/cues.json work/preview.mp4 --matte work/matte.mp4
```

## Inspect a reference or compare a rendered edit

Run `python3 "$S/scan.py" work/preview.mp4 work/check.json --ref DgfrbSrzLdW` with any of the 27 shortcodes in [the index](reels.md). Omit the reference for a new local source. The [stored signals](signals.json) are numerical measurements. Compare the opening, middle, reveal and close in context. Use the strongest audio times to locate accents on the waveform. With a silent source, mark actions by hand.

The visual_s times come from FFmpeg scdet scores of at least 10, separated by 0.20 s on a 160 px proxy. A flash, high-speed motion or crop can trigger the detector. A gradual graphic change can escape it. mean_y and mean_sat are FFmpeg signalstats averages on that proxy. audio_ranked_s lists candidate transient times in descending strength from a mono 16 kHz signal, measured with a 50 ms window and 10 ms hop. Speech can trigger it. Never auto-cut on every marker. Manually review a low-change section and every proposed join. Only the ten annotated sources feed the speech planner.

## Dialogue

1. Finish the cut and prepare the plate as above. The plate starts at zero. If the picture is recut later, transcribe and plan again.
2. Generate words with the transcribe command in the quick path.

For Telugu use a multilingual model: `--language te --model large-v3`. It is slow on a CPU, so run it in the background on longer clips, or use `medium`. Telugu and mixed Telugu-English transcripts need real correction. If the user has a script, put its spelling onto the detected times. If no model can be downloaded, ask for the script and set word times by hand from the waveform. Leave language unset for detection. Only cached models load without `--download`. Existing words work too. The JSON input is a list of objects such as `{"word":"Now","start":0.36,"end":0.61}` in seconds, sorted by onset. Review low confidence, zero-length tokens, silence hallucinations, mixed languages and number fragments. Remove unwanted overlaps, correct first-word onset and verify stresses on the waveform. For multiple takes, transcribe the joined master.

3. Pick `--mode impact`, `--mode proof` or `--mode story`. Optionally pass `--ref DgfrbSrzLdW` for one of the ten annotated references, which overrides mode. `--cut 4 12` starts new groups at zero-based word indices 4 and 12. Specify exact raster rate, e.g. `--fps 30000/1001`. No speech means no invented word timing. Hand-author visual beats from contact frames and audio accents in that case.
4. Read the cue JSON and sibling SRT. Timings use inclusive in_f, exclusive out_f. first and stop are the original half-open token range. Each word's f is its absolute reveal frame. focus indexes a word within the beat. review contains absolute word indices. The SRT is a transcript draft. Repair punctuation, line breaks, long lines, timing and reading speed independently. A one-word graphic can coexist with a grouped accessibility subtitle. Return separate tracks if both would collide.

### What the fit does

[timing.json](timing.json) includes reviewed landmarks in seconds and fitted log-duration parameters. One interval spans two adjacent landmarks, sometimes within a single shot. Start times under 3 s are the opening set. Later intervals are the body. For each family and phase, take the mean and population standard deviation of ln(seconds). A single-reference fit adds three samples' weight at the family log mean to reduce sparse-opening bias. The planner finds consecutive groups minimizing duration mismatch, broken sentences, orphan words and crowded phrases. Punctuation and pauses favor a boundary. Gaps of 0.48 s or more force a split. No audio is cut or sped up. Rhythm guides the groupings. A deliberate silence, final hold or evidence screen can exceed the distribution.

| Profile | Opening median, middle 50% | Body median, middle 50% |
|---|---|---|
| Impact | 0.91 s, 0.73–1.31 | 1.42 s, 1.13–1.75 |
| Proof | 1.57 s, 0.74–2.10 | 1.36 s, 0.93–1.95 |
| Story | 1.80 s, 1.57–2.70 | 1.46 s, 1.06–1.96 |

The opening groups have only 14, 8 and 7 observations respectively. Treat them as starting points. The SRT and initial quiet layouts are deliberately conservative. Inspect and art-direct every beat before rendering. Group or separate speech fragments at a cause, number, contrast or breath. For a quick speaker combine several function words before a single kinetic hit. For slower delivery sustain one object or angle through the pause. Keep any readable hero or proof on screen after its entry.

## Separate the timing from the art direction

Choose a timing family or reference for the pace. Choose a visual treatment independently using [the adaptation guide](adaptation.md). Author the direction file yourself from the material. The creator does not need to fill out a form. Omit --direction for a plain timing pass. The optional --look flag overrides the project's starting look. None of the reference IDs assigns a color, phrase, genre or font.

The [look library](looks.json) provides optional starting points. auto picks hue families from nine frames of the current plate, with neutral fallbacks for low-color footage. Each preset uses its own bundled fonts. precision uses geometric type and a lateral reveal, editorial pairs serif faces with a soft lift, kinetic uses a fast scale hit, playful uses rounded display type and a bounce, tactile uses slab lettering, and noir uses hard cuts. Mix, replace or omit any of these. These are suggested adaptations. New projects can supply their own palette, fonts and motion without editing the library.

Example for a three-part line, “Turn the dial. Watch the signal. Now listen.” Prepare the shot changes upstream. Force starts with `--cut 3 6` if needed. The shot data below selects treatments by the stressed word in the actual timed transcript.

```json
{
  "brief":"Explain a radio tuner through a hand movement and a real waveform.",
  "look":"precision",
  "palette":{"field":"#162044","ink":"#FAF9F1","accent":"#7DF4D8","second":"#F5D86A","third":"#CCB9FF"},
  "shots":[
    {"at_word":2,"layout":"arch","shot":"Top-down dial","motion":"Follow the rim","sound":"Switch click","y":0.5},
    {"at_word":5,"layout":"quiet","shot":"Side macro then a real trace","highlight":true,"accent":"@second","y":0.68},
    {"at_word":7,"layout":"clean","shot":"Hold on the listener","sound":"Drop the backing track"}
  ],
  "word_styles":{"0":{"color":"@third","font":"heavy"}}
}
```

at_word is an absolute zero-based word index. It selects the containing beat and sets its emphasis without moving any boundary. The first and last words of a phrase are determined by the timing pass. If two different shots must land inside one phrase, split at the desired new start with --cut. For connected wording that needs one visual treatment across several caption groups, merge those picture beats by hand and leave the SRT intact.

Use word_styles to color or restyle words in quiet, arch and stack layouts. For a wall or lockup, use the beat's accent and title_font. Room uses ink for its back plane, left_ink and right_ink on its sides, and accent for the ceiling. Optional notes such as shot, sound and motion describe work to perform in the picture or audio edit. A note alone does not change footage.

## Compositing type

Finish source selection, shot reframes, clean cutaways, tracked imagery, effects plates and grade in the picture edit. The compositor adds editable typography to the locked master. `--stills auto` writes a contact sheet of every lettered beat, once entering and once settled. `--stills 12,40,77` shows chosen frames. Use it after every change to the plan, and render video only when the stills hold up. It maps the master's first optional audio stream and re-encodes AAC. It does not synthesize effects, perform rotoscoping, switch shots, transcribe while rendering or mix sound. Finish sound separately or supply an already mixed master.

The root needs fps and a sorted, nonoverlapping beats list. Gaps pass the source through. You may add shot, cue, hold, sound and other production notes. Each composition can run across multiple subtitle groups. Edit the words array for what is visible. The text field alone is a transcript note. Keep the unchanged transcript and SRT separately. All positions use fractions of frame width or height. Sizes marked L use the shorter side.

| layout | Controls and placement |
|---|---|
| clean | No lettering. Optional mono or solid bg works on all layouts. |
| quiet | Cumulative words, one or two lines. Set x, y, size (factor), highlight (true for accent on focus). Thin type needs clear contrast. |
| arch | Words enter along a circular arc. Set x and y to its center, radius in L, span as a maximum in degrees, tilt and drift in degrees, size as a scale factor. y is the circle's center, not the words, which sit one radius higher. A guessed y easily puts text across the eyes. With a matte, `matte.py path` prints an x and a highest safe y for the beat. Without one, start at the head's top plus 0.13 in 9:16, or plus 0.23 in 16:9, and check the stills. Reposition per shot. Use short words or hand-set a longer run along a custom curve. |
| stack | Show short words or phrases on successive lines. Emphasize the focus word at its own timestamp. Set width, height, x, y and size. Keep each line short. |
| wall | Title or focus word. Choose width, height, x, y, accent, optional ink_frames and absolute hit_f. Use behind with a matte or a clear separate field. The earlier white_frames key still works. |
| room | A title on a back plane and two sides with a ceiling word. Set sides_f, left_ink and right_ink. Set behind for a subject cutout. Title starts with the beat. |
| lockup | Display word plus a separate italic line above it. Set title, script, script_f, hit_f, width, height, x and y. Optional script_y is its center as a fraction of frame height. script_angle is in degrees and script_shadow is a boolean. Verify contrast when deliberately overlapping type. |

Set palette values as #RRGGBB. Use any extra named color roles you need. Refer to them with @name, or supply a literal color for a beat's ink, accent, bg, left_ink, right_ink or a word's color. The root palette is shared. A beat palette takes priority. The field color only fills the picture if bg is set to @field. When a palette role has no explicit override, the renderer adjusts its contrast against the first frame's approximate text area or a solid field and holds it for that beat. Check every settled frame on detailed or moving backgrounds. Explicit colors are preserved.

Set entry to lift, cut, slide, slam or bounce, and rise to the entrance duration in seconds. Set case to keep or upper and fit to natural or stretch on a wall or lockup. Projection always fills its planes. A word may use a font role such as body, heavy, display or italic. Set title_font or script_font to swap roles. Each beat can override look, fonts and motion settings. Example at 24 fps, with a matte and a change from spatial type to a quiet hold.

```json
{"fps":"24","look":"kinetic","beats":[
  {"in_f":0,"out_f":30,"layout":"room","title":"MAKE","ceiling":"NOISE","sides_f":9,"behind":true,"left_ink":"@second","right_ink":"@third"},
  {"in_f":30,"out_f":50,"layout":"quiet","words":[{"text":"Then","f":30},{"text":"stop.","f":38,"color":"@accent"}],"focus":1,"y":0.64},
  {"in_f":50,"out_f":82,"look":"editorial","layout":"lockup","title":"Silence","script":"Listen to the","script_f":50,"hit_f":55,"bg":"@field"}
]}
```

Fonts come from `assets/fonts`, so a look renders the same on any machine. To use a brand font, set `fonts` in the plan or beat with roles display, body, heavy and italic, each a file path or the file name of an installed font. A word with characters its font lacks, such as Telugu or ₹, switches to a bundled font that has them, and an error names any text none can draw. Telugu is shaped as whole words. Never split an Indic word into code points for animation.

For precise moving masks, animated paths, long phrases, simultaneous front and back type or nonplanar surfaces, use a custom compositing pass. The helper supports one layout per beat, static centers (stream paths can move), flat plane projection and optional subject separation. Keep titles short. Preview at target size to catch overflows or squeezed glyphs. Check final fps, duration, color tags, channel layout, level and sync after remuxing.

## Cutting out the speaker

```bash
python3 "$S/matte.py" make work/cut.mp4 work/matte.mp4
python3 "$S/matte.py" check work/cut.mp4 work/matte.mp4 work/matte-check.jpg
```

Look at the check image, which shows the person over green. Green showing through the head or shoulders, or patches of room kept around them, will look broken behind large type. Try `--model hq`, which downloads a larger 16 MB model with fuller bodies and cleaner clothing. Thin hair, hands near the lens, held props and several people are still hard. If the edge stays bad, put type in real empty space or go full frame with `bg`. Set `"behind": true` on beats where the person covers the type. Any other tool's matte works too: white person, black background, soft edges, same aspect, rate and length.

## Flowing silhouette captions

Use stream for a connected moving phrase. Choose one breath inside one shot, never across a cut. Trace the path from the matte for exactly that beat's frames.

```bash
python3 "$S/matte.py" path work/matte.mp4 work/path1.json --in-f 0 --out-f 64
```

Put the file name in the beat as `"path_keys":"path1.json"`, relative to the plan. The path stays above hair and shoulders and follows the movement. Raise `--clearance` (default 0.075 of the short edge) if letters touch, for example with size above 1. The same command prints a safe center for an arch over those frames. A headroom warning means the frame has no space, so reframe or use another layout. Preview the fastest head movement and tightest bend. Avoid extra zooms.

Example beat at 24 fps
```json
{"layout":"stream","in_f":0,"out_f":64,"path":[[0.04,0.57],[0.28,0.36],[0.5,0.28],[0.72,0.36],[0.96,0.57]],"read_at":0.58,"size":0.84,"gap":0.032,"focus":2,"hold":0.34,"words":[{"text":"Let","f":3},{"text":"it","f":11},{"text":"float","f":20},{"text":"away","f":36}]}
```
Coordinates are fractions from top left. To hand-draw a route instead, use path as above for a still subject, or path_keys as an array of objects with absolute frame f and matching points arrays, interpolated linearly. Word frames strictly increase. Each word reaches read_at along the curve on its cue. A longer interval lets a stressed word linger. Focus is zero based. Hold is seconds after the last cue. Reserve extra frames for the exit. Use the current project's type and palette.

## Sound and final check

Add sound after the picture is right. Mix effects under the voice and keep consonants clear, then set the level without re-encoding the picture.

```bash
ffmpeg -i work/preview.mp4 -i work/whoosh.wav -filter_complex "[1:a]adelay=2080:all=1,volume=0.35[s];[0:a][s]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-14:TP=-1:LRA=11,aresample=48000[a]" -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -movflags +faststart work/final.mp4
ffprobe -v error -show_entries stream=codec_type,duration,color_space -of default=nw=1 work/final.mp4
```

Use music and effects the user supplied or that are cleared. If none exist, simple synthesized hits and air passes from FFmpeg are fine. Say so. Then look at frames of the final file itself at its biggest moments and its last second.
