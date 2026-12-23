# Concept Explainer

Watching a lecture is not the same as understanding it. Concept Explainer turns a lecture video
(and its notes) into a short interactive lesson: a few ideas, each with a graphic to operate, a question
to predict the answer to, and a link back to the moment in the lecture it came from.

**[Open the demo](https://vedikakataria.github.io/concept-explainer/)** (nothing to install)

![A lesson about halving a sorted list, with the search graphic after two checks](docs/lesson.png)

**Status:** the player, the lecture reader, the AI steps and the local app are built. The lesson online now was
written by hand. Lessons made from real lectures, and the checker's score, are still to come.

## How it works

```
lecture video + notes                        on my computer (Python)
  -> transcript with times (Whisper) + pictures of the slides (ffmpeg) + notes text
  -> one record of small chunks, each with an id and its time or page
  -> an AI model lists the ideas, chooses which to teach, and writes the lesson
  -> code validates it; every claim is checked against its source chunks
  -> lesson.json  ----------------------->  static website (React, TypeScript)
```

| Folder   | Language                 | Job                                                 |
|----------|--------------------------|-----------------------------------------------------|
| `maker/` | Python                   | Turns a lecture into a lesson file, on one computer |
| `web/`   | React, TypeScript, Vite  | Plays lesson files. A static site with no server    |

The lesson file (JSON, described by `lesson.schema.json`) is the only thing the two halves share.

**What the AI decides, and what code decides.** The model picks ideas, writes the words and suggests numbers.
Code decides where an idea came from (an idea that names a source which does not exist is rejected), adds the
credit and licence, validates the format, and recalculates the answers to search questions. A lesson with
an unsupported claim or a miscalculated answer cannot be published.

## Measured so far

| What | Result |
|---|---|
| Transcribing a 9.5-minute lecture on a laptop with no graphics card | 6 minutes (Whisper `base`, with other work running) |
| Checker: deliberate mistakes caught | not measured yet |
| Checker: correct claims wrongly flagged | not measured yet |
| Students who answered a new question correctly after a lesson | not tested yet |

## What does not work well

- There is only one graphic, a row of numbers being searched, so only ideas about searching can become lessons.
  Other ideas are left out and reported.
- The checker is itself an AI model, so it can miss a wrong claim. A person must read every lesson.
- A lecture whose picture never stops moving gives no stills, only speech.
- Whisper mishears some words, and the smallest models mishear more.
- The model's free tier allows 20 requests a day, and at busy times requests fail. A run keeps its finished steps
  and carries on later.

## Licences of the lectures

Every lesson shows the credit and licence of its lecture. A lesson made from a CC BY-NC-SA lecture is
shared under the same licence and must not be used commercially.

## How to run it

You need Node.js 20 or newer, Python 3.11 or newer and git.

### Web (the player)

```
cd web
npm install
npm run dev      # opens on http://localhost:5173
npm test         # runs the tests once
npm run build    # makes the static site in web/dist
```

Lessons live in `web/public/lessons/<id>.json`. Open one at `http://localhost:5173/?lesson=<id>`.
Before `dev` and `build`, `npm run lessons` writes `web/public/lesson-list.json` for the home page.

### Maker (Python)

Windows (PowerShell):

```
cd maker
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
pytest
```

macOS / Linux:

```
cd maker
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
pytest
```

**All maker steps in one command.** It can be stopped (Ctrl+C) and run again to carry on:

```
cd maker
python -m maker.run path/to/lecture.mp4 --notes path/to/notes.pdf --id dsa-3
```

It runs transcribe, stills, notes and sources in order, then the AI steps described below, and keeps each step's state in
`work/<lecture-id>/job.json`. A finished step is skipped next time unless its input file or
its settings changed; then that step and every later one run again.

The maker also needs **ffmpeg** (reads the sound from videos):
`winget install --id Gyan.FFmpeg -e` on Windows, `brew install ffmpeg` on macOS,
`sudo apt install ffmpeg` on Linux. Open a new terminal afterwards.

Transcribe a lecture on this computer with Whisper (the model is downloaded once, then works offline):

```
cd maker
python -m maker.transcribe path/to/lecture.mp4            # id made from the file name
python -m maker.transcribe lecture.mp4 --id dsa-lecture-3 --model small --language en
```

This writes `work/<lecture-id>/audio.wav` and `work/<lecture-id>/transcript.json` (segments with
`start`, `end` in seconds and `text`). The default model and language are in `maker/settings.toml`.

Save a picture each time the slide or board changes:

```
python -m maker.stills path/to/lecture.mp4                  # slides
python -m maker.stills path/to/lecture.mp4 --max-gap 20     # board lectures
```

This writes `work/<lecture-id>/stills/still-NNN.jpg` and `work/<lecture-id>/stills.json` (each
still's id, the time it appeared and its file). Thresholds are in `maker/settings.toml`.

Read the notes (PDF) and combine everything into one record of small chunks:

```
python -m maker.notes path/to/notes.pdf --id <lecture-id>   # warns about pages with no text
python -m maker.sources <lecture-id>                        # writes work/<lecture-id>/sources.json
python -m maker.chunk <lecture-id>                          # list every chunk
python -m maker.chunk <lecture-id> transcript-007           # one chunk and where it came from
```

Use the same `--id` for a lecture's video and notes. Chunk ids look like `transcript-007`
(speech), `still-003` (picture) and `notes-p4-2` (notes page 4, part 2).

Check a lesson file's format:

```
cd maker
python -m maker.validate ../web/public/lessons/binary-search.json
```

## Making a lesson with the AI model

After the steps above, four more use Google's `gemini-3.8-flash`: **ideas**, **choose**, **write** and
**check**. Put your key in `maker/.env` (git ignores it) as one line: `GEMINI_API_KEY=your-key`.

**In the browser**, on your own computer:

```
cd web
npm run build            # once, so finished lessons can be opened
cd ../maker
python -m maker.app      # then open http://127.0.0.1:8420
```

**Or in the terminal:**

```
python -m maker.run lecture.mp4 --id dsa-3 --title "Lecture 3" --credit "A. Teacher" --licence "CC BY 4.0" --url https://...
python -m maker.publish dsa-3      # copies it to web/public/lessons/ if it passed its check
```

Add `--no-ai` to stop before anything is sent to the model.

- Before the first call of a run, the size and highest cost are shown, and nothing is sent without a yes.
- A run stops at `max_calls` requests (`maker/settings.toml`).
- An idea whose chunk ids do not exist is rejected, so the model cannot invent a source.
- An idea that no graphic fits is left out and reported.
- Publishing is refused if a claim is unsupported, an answer is miscalculated, the lesson changed after its
  check, or the licence is empty.
- On Gemini's free tier, Google may use what you send to improve its products. Do not send private notes.

Measure how well the checker works by planting deliberate mistakes (the file format is in `maker/maker/measure.py`):

```
python -m maker.measure path/to/mistakes.json
```

## Publishing to GitHub Pages

`.github/workflows/deploy.yml` runs on every push to `main`: the maker tests, the validator on every
lesson, the web tests, then a build published to GitHub Pages at
`https://<user>.github.io/<repository>/`. A failing test stops the publish.

One-time setup: create a **public** repository on GitHub, push to `main`, then in the repository's
Settings → Pages set Source to **GitHub Actions**.

## Privacy

Keys go in `.env`. `.env`, videos, transcripts and the `work/` folder are kept out of git
by `.gitignore`.
