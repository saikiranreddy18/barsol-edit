---
name: barsol-edit
description: Edit talking-head clips, Reels, Shorts and commercials in the Barsol Media (@barsolmedia) style - fast motivated cuts and angle changes, kinetic type behind the speaker, words that flow around the head and shoulders, 3D type rooms, art-medium shifts and sound-synced reveals. Use whenever the user says Barsol, Barcel or Bar Salt, asks for "text behind me", silhouette or flowing captions, captions that follow the body, premium kinetic typography on their own footage, or wants a reel paced like a high-end agency edit, even if they do not name the style. Also use to plan the script, shot list and cue map for such a reel before filming, or to compare an edit with a Barsol reference. Works in any genre and language, including Telugu. Not for plain trimming, simple subtitles, clean screen-recording tutorials, or fully AI-generated or cartoon videos.
---

# Barsol Reel Editor

**Transfer how the edit works, not what it looked like.** Keep the rhythm, motivated angle changes, type choreography, depth and sound sync. Invent the wording, palette, type and visual world from the user's own story, footage and brand. The studied reels are red and studio-lit because that suited them. Copying their colors, catchphrases or end card makes a knock-off, and it rarely suits the new subject.

## What is here

| File | Use it for |
|---|---|
| [references/adaptation.md](references/adaptation.md) | Read for every new brief. Turning a reference into a new subject, palette and genre |
| [references/reels.md](references/reels.md) | Picking a lead rhythm from 27 studied reels, with timestamps |
| [references/direction.md](references/direction.md) | Shot recipes, typography, AI inserts, action-led edits, sound, delivery check |
| [references/tools.md](references/tools.md) | Read before running anything. Commands, plan format, every layout option |
| `scripts/pace.py` | Transcribe, then group words into timed beats |
| `scripts/matte.py` | Cut out the speaker, check the cutout, trace a caption path around them |
| `scripts/compose.py` | Preview stills, then render type onto the locked cut |
| `scripts/scan.py` | Measure cuts and audio accents, compare with a reference |

Fonts (Latin and Telugu) and the cutout model are bundled. `timing.json`, `signals.json` and `looks.json` are data for the scripts. There is no need to read them.

## Which job is this

- **Footage supplied.** Deliver a finished video, not a plan. Follow the workflow below. Decide palette, type and beats yourself and mention the choices. Ask only when something blocks the edit, such as a missing file or unclear take.
- **Topic or script only.** Write a speakable hook, turn, evidence, payoff and optional close, then a shot list and provisional cue map with moves, props, light, angles and clean plates. Keep a supplied script's voice and language mix. Label times as estimates until the voice is recorded.
- **A named reference.** It wins for the traits asked for. Instagram links usually cannot be opened from here, so use the index, or ask for a file if the reel is not in it.
- **No speech** (sport, food, event, property). Follow the action-led route in direction.md, with music, contact and reactions as the clock.

## Workflow

1. **Inspect.** Run ffprobe on the footage, look at frames through its length, and note faces, hands, headroom, screens and sound. Work on copies in a `work` folder.
2. **Lock the cut.** Choose the best lines and reactions, remove dead air, and keep breaths that carry intention. Make the plate as shown in tools.md. All later timing depends on it, so redo timing after any recut.
3. **Pick the rhythm.** *Impact* for a challenge, reversal or pitch. *Proof* for a list, case study or comparison: lock one geometry and change its contents. *Story* for a metaphor or mini-film: carry one object through the changes. Choose the look separately.
4. **Transcribe and plan.** Correct names, numbers and mis-heard words before planning. The planner only groups words and defaults every beat to a quiet caption. Choosing the stressed word, the layout and the emptiness is your job.
5. **Direct the beats.** Give each beat a purpose, then a treatment. Alternate density with rest. Two or three big moments in 30 seconds land harder than one on every line, and the same template on every sentence fails this style. Leave the frame clean when the action does the work.
6. **Cut out the speaker** if any type goes behind them or flows around them. Check the cutout before relying on it.
7. **Preview stills, look at them, fix, repeat.** Stills take seconds and a render takes minutes. Look for letters over eyes or mouth, clipped words, weak contrast, bad cutout edges and an unreadable settled state.
8. **Render, add sound, verify.** Check a contact sheet of the finished file, its duration and its audio stream. Deliver the video, plus the SRT when useful. Say briefly what was approximated and what would need new footage.

## Choosing type for a beat

| The moment | Layout |
|---|---|
| Connected thought with room around the head | `stream` along a traced path |
| Opening claim worth surrounding the speaker | `room`, with a cutout |
| One-word verdict or number | `wall` behind the speaker, or `lockup` full frame |
| Short phrase leaning on the speaker | `arch` |
| Two or three words building to a hit | `stack` |
| Explanation, evidence, emotion | `quiet` or `clean` |

For a **stream**: use one breath of speech in one uninterrupted shot, reveal each word as it is spoken, let the phrase drift, then clear the frame. Add no zoom under it, because the moving words are already the motion.

## Honest limits

The compositor adds type to a finished cut. It does not switch shots, generate footage, track objects or mix sound. Do those with FFmpeg, another compositor or a generator that is actually available, and check that it exists before promising it. With a single take, get angle changes from measured crops or cutaways. Never mirror a face to fake an angle. Never invent numbers, quotes, screens or results as proof.

## Learning a new reference

Measure shot, layout, text and audio cues as separate tracks, with first visible, readable, hold and exit frames. Keep these as project notes and use them for that project. Treat one example as an exception and a repeated choice as style.
