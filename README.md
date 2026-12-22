# barsol-edit

A Claude skill that edits talking-head clips and Reels with premium moving type: words that go behind you, flow around your head and land on your voice.

![The six built-in looks: Precision, Editorial, Kinetic, Playful, Tactile and Noir](docs/looks.jpg)

## Install

**Claude Code**

```bash
git clone https://github.com/saikiranreddy18/barsol-edit ~/.claude/skills/barsol-edit
```

**Claude app:** clone or download this repo, make sure the folder is named `barsol-edit`, zip that folder, and upload it where you manage your skills.

## Use

Attach a clip and ask in plain words:

- "Edit this clip in the Barsol style"
- "Put the word FREE behind me when I say it"
- "Make the captions flow around my head"
- "Plan a 30-second reel about my cafe, with a shot list"

## How it works

```mermaid
flowchart LR
  A[Your clip] --> B[Words timed<br>to your voice]
  B --> C[You cut out from<br>the background]
  C --> D[Type placed around<br>or behind you]
  D --> E[Still frames checked]
  E --> F[Finished video]
```

## What is inside

| Part | Job |
|---|---|
| `SKILL.md` | Instructions Claude follows |
| `scripts/pace.py` | Transcribes and times the words |
| `scripts/matte.py` | Cuts out the speaker and traces their outline |
| `scripts/compose.py` | Previews and renders the type |
| `scripts/scan.py` | Compares an edit with a studied reel |
| `references/` | Style notes from 27 reels, and the technical guide |
| `assets/` | Fonts (English and Telugu) and the cutout model |

Needs Python 3.10+ and FFmpeg. The Python packages are listed in `references/tools.md`, and Claude installs them when needed.

## Good to know

- Telugu captions render correctly. Automatic Telugu transcription is less reliable, so check the words before rendering.
- Loose hair and fast hands are the hardest things to cut out cleanly.
- It adds type to your cut. It does not generate footage.

## Credits

Unofficial. This is a study of the editing style of [Barsol Media](https://www.instagram.com/barsolmedia/), who did not make or endorse it. No footage of theirs is included.

Fonts are under the SIL Open Font License ([details](assets/fonts/LICENSES.txt)). The cutout model is Google's MediaPipe Selfie Segmenter, under [Apache 2.0](assets/models/APACHE-2.0.txt).
