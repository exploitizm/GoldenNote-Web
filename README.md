# GoldenNote Website

The static website of GoldenNote, the karaoke game. The pages live in `site/` and build into `dist/` (ignored by git). They use plain HTML, CSS and two small progressive-enhancement scripts (`site/js/stage.js` and `site/js/trailer.js`), work with JavaScript disabled, serve their own subsetted fonts from `site/fonts/` and make zero external network requests.

This folder is self-contained: it needs only Python 3 (and, for `make verify`, Python's playwright).

## Building, previewing, and verifying locally

```bash
make                       # builds site/ into dist/ and checks it
make run                   # serves dist/ on http://127.0.0.1:8080
make run PORT=8090         # use another local port
make test                  # tests of the build and the local server
```

`make` runs `tools/build.py`, which:

- Copies `site/` to `dist/` and renders the download rows in `index.html` from `site/releases.json`.
- Checks HTML structure (`<!doctype html>`, `lang`, `<title>`, `<meta name="description">`, `og:image`, strict CSP `<meta>`, matching tags, `alt` attributes on every `<img>`, no inline styles/scripts/handlers, no duplicate `id`s).
- Checks every local link and `#anchor` target.
- Rejects outside URLs (`http://`, `https://`, `//`) and forbidden words (AllKaraoke, old working names, Sony module filenames, local paths, email addresses, private LAN IPs).
- Verifies that `site/_headers` sets a strict `Content-Security-Policy` with `default-src 'none'` and `frame-ancestors 'none'`.
- Verifies that font licence texts sit beside the web fonts in `site/fonts/`.
- Enforces size budgets: first view under 500 KiB and whole `index.html` page under 2 MiB (using the WebP assets).

To verify in headless Chromium (zero external requests, zero console/HTTP errors, zero horizontal overflow) and capture screenshots into `build/screenshots/` (ignored by git):

```bash
make verify
```

## Homepage trailer

The Watch trailer link points directly to `site/media/goldennote-trailer.mp4`. Without JavaScript the browser opens that link. With JavaScript the 65-second trailer opens in a native dialog. The player requests the MP4 only after activation, so the on-demand video is separate from the page budgets. Both CSP policies allow only same-origin media. Serve MP4 files with byte ranges to support seeking.

The website copy is a 720p H.264/AAC encode of GoldenNote-Party-Trailer.mp4. Update the duration in the link and browser check if replacing it with a different cut. The build copies the video into dist along with the site assets.

## Refreshing the artwork

The logo, stage, icons and social preview use the GoldenNote Disco kit. The SVG stage moves the stars away from the headline and controls. The phone images show the LAN page in Chromium, using a simulated microphone. All assets are local to this repository.

For new game captures, run `make host-snapshots SNAPSHOT_ARGS="build/disco all 960 540"` in the game checkout. Use fictional fixtures only. Export each as WebP with a JPEG fallback and keep the image dimensions and alt text in sync.

| Site filename | Game capture |
| --- | --- |
| screen-party | phase3f/1080/party-dashboard |
| screen-games | phase3f/1080/games-menu |
| screen-challenges | phase3b-challenges-grid |
| screen-home | 01-home |
| screen-phones | phones-connected |
| screen-mics | mics-four |
| screen-results | results-four |
| screen-online | 11-online-room-4 |
| screen-songs | 02-songs-favourite (test-fixture notice about unreadable files removed) |

Three images are PS5 footage taken from `GoldenNote-Party-Trailer.mp4`, which uses GoldenNote's own song: hero-singing (0:29.5), screen-audience (0:11) and screen-championship (0:53.7). The dark snapshot background is a stand-in for the video, so don't use the `crowd-*` captures for the hero.

## Updating downloads

Edit **`site/releases.json`** — it is the single place that controls every platform's release status and link. Run `make` to regenerate `dist/index.html` and re-run all checks.

## Verification of statements on the site

Every factual claim on the website maps to a file in the GoldenNote game repository, or to a decision (D-…) or task (T-…) of its planning notes:

| Statement on the website | Source |
| --- | --- |
| Name is GoldenNote; free software under GPL-3.0-or-later | `LICENSE`, `README.md`, decisions D-001, D-041 |
| Disco palette (plum `#310832`, cream `#ffebc9`, coral `#ff406c`, turquoise `#18d1c9`, gold `#ffd00a`) | `docs/UI.md` |
| Game icon design (gold note with a sparkle and three trailing pitch bars) | `sce_sys/icon0.png` |
| Game screenshots use synthetic/fictional songs only (`Signal Bay`, `Bella Stella`, `Ciel de Néon`, etc.) | `build/snapshots/` from the game's `make host-snapshots`, `host/fake_songs.cpp`, `tests/fixtures/charts/` |
| Phones act as wireless microphones in the phone browser with no app; up to 4 phones; pitch detection runs on the phone; voice never leaves the phone | `assets/phone/index.html`, `assets/phone/phone.js`, `assets/phone/pitch.js`, decisions D-029, D-034, D-035 |
| Phone server listens on local TCP port `8443` (fallbacks `9443`, `10443`, `18443`, `28443`, `38443`) using a local self-signed HTTPS certificate | `src/net/server.hpp`, `src/net/identity.cpp` |
| Up to 4 singers, solo or duets, Easy/Normal/Hard, golden bonus notes, live pitch trails, per-line accuracy, local high scores | `docs/UI.md`, tasks T-004, T-015, T-021, T-023, T-028 |
| Microphones screen: live levels, singer assignment, Calibrate all or single mic with clicks, 5 ms manual steps | `docs/UI.md`, tasks T-009, T-052 |
| Display timing offset for lyrics vs TV sound | task T-066 |
| UltraStar `.txt` chart compatibility; no songs included; search, language filter, duets filter, sort, covers, previews | `README.md`, `docs/UI.md`, decisions D-003, D-004, tasks T-002, T-014, T-016, T-020 |
| Song folders: PS5 `/data/GoldenNote/songs/`, PS4 `/data/GoldenNote/songs/`, Windows `Documents\GoldenNote\songs`, Linux `~/GoldenNote/songs` | `docs/PC.md`, `docs/PS4.md` |
| Party Mode: phone requests, queue, fair turns, host approval, countdown, recovery; local only | `docs/PARTY.md` |
| Eight party games, singer and microphone limits | `docs/GAMES.md`, `docs/COOPERATIVE.md` |
| GoldenNote Cup, Superstar League, Party Decathlon, World Tour, custom championships | `docs/CHAMPIONSHIPS.md` |
| Nine challenges, off by default, separate records | `docs/MODIFIERS.md` |
| Audience reactions, votes, predictions and ballots; off by default, never affects scores, private votes | `docs/AUDIENCE.md` |
| Online rooms: 5-letter code, up to 4 consoles and 8 singers, cross-system (PS5, PS4, Windows, Linux), no accounts, word-list names, chart fingerprints, scores & pitch trails only, off by default | `docs/ONLINE.md`, `server/PROTOCOL.md`, decisions D-036, D-037, D-038 |
| Room server runs on Cloudflare Workers + Durable Objects; provider sees IP address; no jailbreak/serial/other-title info sent | `docs/ONLINE.md`, `server/PROTOCOL.md` |
| PS5 status: homebrew consoles only; tested on firmware 12.70 with ShadowMount+; DualSense mic + phones; PS5-to-PC online room tested | `README.md`, tasks T-001, T-007, T-039, T-063 |
| PS4 status: homebrew consoles only; tested on PS4 (720p H.264, phones, scoring); wired DS4 headset supported, not yet tested; needs two graphics modules from user's own console (never included); online rooms awaiting console test | `docs/PS4.md`, the sharing checklist, tasks T-054, T-067 |
| Windows status: native build tested for scanning, singing, and room server; supports choosing up to four local mics | `docs/PC.md`, tasks T-031, T-032, T-065 |
| Linux status: developer build (`make pc` / `make run-pc`) using system libraries, not a standalone package | `docs/PC.md`, the sharing checklist |
| Not built yet: leaderboards, built-in song library, SingStar USB microphones on consoles | the roadmap, `docs/ONLINE.md`, tasks T-010, T-044–T-047 |
| Third-party credits, Independent JPEG Group notice, licences, font licences | `THIRD_PARTY_NOTICES.md`, `licences/components.json`, `third_party/fonts/` |
| Local logs contain no tokens, cookies, passwords, or voice recordings | `docs/PS4.md`, `docs/PC.md` |

## What to fill in before publishing

Do **not** publish until the items of the project's sharing checklist are resolved:

1. **Sharing blockers (the sharing checklist and its decisions):**
   - Resolve the ElevenLabs sound-effects licence question (confirm plan or replace the 20 menu `.wav` files).
   - Run a trademark check on the name *GoldenNote* (D-041).
   - Prepare Corresponding Source archives (own source via the game's `tools/make-source-archive.sh`, pinned upstream archives, and MSYS2 source packages for Windows).
2. **Project page & contact links:**
   - Replace `"project_url": ""` in `site/releases.json` and the `"project page (link coming when published)"` placeholders in `site/index.html`, `site/help.html`, `site/credits.html`, and `site/privacy.html` with the public repository URL.
   - Note: once you intentionally add your public project-page link, update `OUTSIDE_URL_RE` / allowlist in `tools/build.py` to allow only that exact project-page origin.
3. **Downloads:**
   - Update `site/releases.json` with `available: true`, `version`, `url`, and `source_url` for each platform you publish, then run `make`.
4. **Open Graph URL (optional, for social link previews):**
   - If you host on a custom domain, set `og:url` and make `og:image` an absolute `https://<your-domain>/img/og-preview.jpg` URL in the four HTML files.

## How to publish

### Option A: Cloudflare Pages (recommended for `_headers`)

Cloudflare Pages honors `dist/_headers` directly, delivering `Content-Security-Policy` (including `frame-ancestors 'none'`), `X-Frame-Options`, `X-Content-Type-Options`, `Referrer-Policy`, and `Permissions-Policy` as HTTP response headers.

1. Run `make` locally (or configure the Cloudflare Pages build command as `python3 tools/build.py`).
2. Set the **Build output directory** to `dist`.
3. Attach your custom domain or use the assigned `*.pages.dev` address.
4. After deployment, inspect the network tab in a browser to confirm zero external requests and verify the response headers from `_headers`.

### Option B: GitHub Pages

1. Every push to `main` runs `.github/workflows/pages.yml`, which tests the site, builds `dist/` and publishes it at `https://exploitizm.github.io/GoldenNote-Web/`. The repository's Pages source must be set to GitHub Actions.
2. Add a `CNAME` file in `site/` if using a custom domain.
3. **Header note:** GitHub Pages ignores `_headers`. The `<meta http-equiv="Content-Security-Policy">` tag in every HTML page still enforces `default-src 'none'` and self-only resources, except `frame-ancestors 'none'` (which browsers only enforce via an HTTP header). If strict framing protection via HTTP headers is important, prefer Cloudflare Pages or put Cloudflare in front of GitHub Pages.
