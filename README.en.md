[中文](README.md) | **English**

# IELTS Studio

A web practice site for Cambridge IELTS 4–20: section practice, full mock tests, mistake review, vocabulary and saved listening clips. It is plain front-end code with no framework or third-party runtime dependencies. Locally it runs on a small Node server; online it is deployed as a private static site on Cloudflare. The interface can be switched between Chinese and English.

> **The repository is public; the question bank is not.** The original papers, audio and the question data built from them are copyrighted. They stay on the local machine and never go into Git. The online site must sit behind Cloudflare Access, so only listed email addresses can sign in.

## Pages

| Page | Contents |
|---|---|
| `index.html` Home | Library shelf, study overview, goal setting |
| `practice.html` Section practice | Listening, Reading, Writing and Speaking by test; can be retaken |
| `mock.html` Full test | Complete mock tests by book and test |
| `review.html` Review | Saved mistakes with answers and explanations |
| `words.html` Words | Word books and paraphrases |
| `listening-clips.html` Listening clips | Saved listening clips |
| `import-preview.html` Import preview | Checks imported question data |

Practice features:
- Listening and Reading are marked automatically. Table, note, flow-chart and summary questions follow the layout of the original paper so you can fill them in directly.
- In Reading the passage stays fixed while the questions scroll. You can highlight text and add notes.
- Writing counts words. Speaking can record, play back and download.
- **Language switch:** use the 中文 / English button at the bottom of the sidebar, or at the top right of practice pages. Your choice is remembered in this browser. Questions are already in English and stay unchanged; Chinese word meanings and your own notes are not translated.

## Running locally

You need Node.js 20 or later and the local materials (see below). In the project folder run:

```sh
npm start
```

Then open http://localhost:4173. If Windows PowerShell blocks `npm.ps1`, use `npm.cmd start`. Don't open the HTML files directly; modules and the microphone need the server.

## Folder structure

```
frontend/   Site root: page HTML, styles, fonts; features/ page logic, ui/ interface components, lib/ browser modules, data/ resource index
backend/    server.js local server and library API; lib/ server modules; scripts/ import, validation, build and upload scripts
functions/  Cloudflare Pages Function: reads papers and audio under /IELTS/ from R2
resources/  Question bank and word book data (copyrighted parts stay local)
tests/      Node and Python unit tests, browser end-to-end tests
docs/       Design, data import, review and deployment notes
```

### Local-only materials

These are listed in `.gitignore`:
- `IELTS/`: original PDFs, audio and video;
- `WORD/`: source material for the word books;
- `resources/cambridge/`: question data, layouts and images built from the papers;
- `resources/words/`, `resources/synonyms/`, `resources/page-maps/`;
- `dist/`: build output, which contains question content;
- a few repair scripts that embed question text.

A fresh clone needs the source materials added by hand, then the import scripts in `backend/scripts/` to generate the data. Without them, tests that depend on the question data will fail.

## Online deployment (Cloudflare, private)

The online site is hosted entirely on Cloudflare, so it works with the local machine switched off:

| Content | Where it lives |
|---|---|
| Pages, question JSON, question images (about 800 files, 100 MB) | Cloudflare Pages, project `ielts-studio` |
| Library catalog | Generated at build time as the static file `/api/catalog.json` |
| Paper PDFs and listening audio (156 files, 3.4 GB) | R2 bucket `ielts-media`, served at the same paths by `functions/IELTS/[[path]].js`, with seeking |
| Sign-in | Cloudflare Access: listed emails sign in with a one-time code or Google |

Updating the site:

```sh
npm run upload:media   # new papers or audio: uploads only new files
npm run deploy:pages   # changed pages, code or questions: rebuilds dist/ and publishes
```

- If both changed, run `upload:media` first, then `deploy:pages`.
- If a command says you are not signed in, run `npx wrangler login` first.
- Adding or removing people needs no command; edit the email list in the Access policy in Cloudflare Zero Trust.
- If a release goes wrong, roll back to an earlier version under Deployments in the Pages dashboard.

First-time setup, upload scope and limits are in [docs/CLOUDFLARE_DEPLOY.md](docs/CLOUDFLARE_DEPLOY.md) (in Chinese).

## Where data is kept

Practice records, saved words, notes and the language choice are kept in the browser's localStorage; recordings are kept in IndexedDB. None of it is uploaded, so it does not sync between browsers or devices, and clearing browser data deletes it.

## Checks

```sh
npm run check   # syntax check
npm test        # Node and Python unit tests
```

Browser end-to-end tests (`tests/*.mjs`) use the local Chrome over the native DevTools protocol. Start `npm start` first, then run for example `node tests/practice-browser.mjs`. Screenshots go to `artifacts/`.

## Translating the interface

Pages are written in Chinese. `frontend/ui/i18n.js` swaps rendered text for English using the dictionary in `frontend/lib/i18n-en.js`, including content rendered later. A piece of text is replaced only when every Chinese fragment in it is in the dictionary, so question content and word meanings are left alone. When you add new interface text, add its English to the dictionary; `tests/i18n-dictionary.test.js` checks that every value is translated and no key is duplicated.

## Importing questions

Importing a Cambridge PDF takes a few steps:
1. Generate the page map (`npm run import:page-maps`).
2. Extract questions one test and one section at a time, each into its own JSON file.
3. Validate, then check against the original paper by hand or with visual assistance.

No LLM is used to generate question content. PDFs with a text layer are read directly; local Tesseract OCR is used only when there is no text layer.

Import and review progress and methods are recorded in [docs/DATA_IMPORT_PROGRESS.md](docs/DATA_IMPORT_PROGRESS.md) and the audit notes in `docs/` (in Chinese).
