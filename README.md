# Concept Explainer

A student gives the app a lecture video and notes. The app makes a short interactive
lesson: a few ideas, each with a graphic to operate, a question to predict, and a link
back to the moment in the lecture it came from.

## How it is split

| Folder   | Language                   | Job                                                       |
|----------|----------------------------|-----------------------------------------------------------|
| `maker/` | Python                     | Turns a lecture into a lesson file. Runs on your computer. |
| `web/`   | React, TypeScript, Vite    | Plays lesson files. A static site with no server.          |

The lesson file (JSON) is the only thing the two halves share.

## Setup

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

Check a lesson file:

```
cd maker
python -m maker.validate ../web/public/lessons/binary-search.json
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
