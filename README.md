# Chess Game Reviewer

Local web app that analyzes PGN chess games with Stockfish and shows Chess.com-style
Game Review output: Expected Points move classifications (Brilliant, Great, Tricky,
Best, Excellent, Good, Book, Inaccuracy, Mistake, Miss, Blunder), CAPS2-style
accuracy, Game Performance Rating, opening names, key moments, phase grades,
suggested lines, and clock usage.

## Browser WASM engine

The web UI runs **Stockfish 19 Lite single-threaded WASM** entirely in the
browser (`assets/stockfish/stockfish-19-lite-single.js` + `.wasm`) using a Web
Worker. No server-side Stockfish binary is required for the web app. Analysis
settings (Fast / Balanced / Deep) run client-side, with progress and cancel
handled locally.

`assets/opening.json` is fetched by the browser for opening names and Book move
classification.

## Requirements

- Python 3.10+
- `assets/opening.json` opening book
- A modern browser with WebAssembly + Web Worker support
- Server-side Stockfish at `/usr/games/stockfish` is only needed for the legacy
  API/benchmark endpoints (`validate.py`, `benchmarks/run_benchmark.py`).

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install fastapi uvicorn pydantic python-chess
```

## Run

```bash
python app.py
```

Then open <http://127.0.0.1:8001/>. The UI is served directly by the FastAPI
server at `/`.

Change the port with `PORT`:

```bash
PORT=8080 python app.py
```

## Cloudflare Pages static export

Build a static site into `public/` with:

```bash
make sync
```

This copies `index.html`, `assets/` (including `review_engine.js`,
`opening.json`, `moves/`, favicons, logo, and manifest), and
`chess.com/theme/` into `public/theme/` using one-way overwrite. Use
`public` as the Cloudflare Pages output directory (build command: `make sync`).

## Configuration

Engine and model settings are configurable through environment variables or
per-request fields on `POST /analyze`:

| Environment variable | Request field | Default | Meaning |
| --- | --- | --- | --- |
| `STOCKFISH_PATH` | — | `/usr/games/stockfish` | Engine binary |
| `ANALYSIS_DEPTH` | `depth` | `14` | Stockfish search depth |
| `ANALYSIS_MULTIPV` | `multipv` | `3` | Number of top engine lines |
| `ANALYSIS_THREADS` | `threads` | `1` | Engine threads |
| `ANALYSIS_HASH` | `hash_mb` | `64` | Transposition table MB |
| `ANALYSIS_TIME` | `time_limit` | `0` | Optional seconds per position (0 = use depth) |
| `DEFAULT_RATING` | `rating` | `1500` | Fallback player rating |
| `BOOK_PLIES` | — | `20` | Maximum ply for opening-book classification |
| `CAPS2_K` | — | `6.0` | CAPS2 Expected-Points-loss curve coefficient |

Ratings come from PGN `WhiteElo` / `BlackElo` headers unless overridden with
`white_rating` / `black_rating`.

Example:

```json
{
  "pgn": "...",
  "depth": 12,
  "multipv": 3,
  "white_rating": 1200,
  "black_rating": 1250
}
```

## API

The web UI analyzes PGNs entirely in the browser via the WASM worker. The
FastAPI server is used for serving the page/assets and `opening.json`:

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Serves `index.html` |
| `GET` | `/opening.json` | Opening book used by browser-side review |
| `GET` | `/config` | Default model/engine configuration |
| `GET` | `/engine-info` | Server engine info (legacy/benchmark use) |
| `POST` | `/analyze` | Legacy server-side analysis endpoint |
| `GET` | `/results/{game_id}` | Legacy server-side result polling |
| `POST` | `/cancel/{game_id}` | Legacy server-side cancel |

Browser analysis (`assets/review_engine.js`) mirrors `review_engine.py`:
rating-conditioned Expected Points, Classification V2, CAPS2-style accuracy,
performance rating, phases, opening book, and deterministic SEE-based special
moves.

## Models

- **Classification V2** (`review_engine.py`): published Expected-Points ladder
  `Best 0.00`, `Excellent 0.02`, `Good 0.05`, `Inaccuracy 0.10`, `Mistake 0.20`,
  `Blunder > 0.20`; contextual rules for `Book`, `Brilliant` (sound piece
  sacrifice), `Great` (critical swing / only good move), and `Miss` (winning
  position/forced mate squandered). Special rules use player rating and
  deterministic board/SEE tactical analysis. The `Tricky` heuristic is
  disabled by default (`enable_tricky=False`).
- **Accuracy**: CAPS2-inspired Expected-Points-loss score, not ACPL. The exact
  CAPS2 formula is unpublished; coefficients are configurable and calibrated to
  the published CAPS2 distribution and live Chess.com reference games.
- **Performance Rating**: anchored to the player's own rating and expected
  accuracy curve, calibrated to Chess.com's documented Help Center examples
  (`2391 / 75.7% -> 2200`, `2404 / 88.4% -> 2650`).

Chess.com does not publish the exact Expected Points coefficients, CAPS2
formula, Game Rating curve, special-move thresholds, or opening book. Local
approximations are deterministic for a fixed engine configuration.

## Validation / Benchmark

```bash
python validate.py --depth 10
python benchmarks/run_benchmark.py --suite all --depth 10
```

- `benchmarks/reference.json` — curated PGN reference games and documented
  performance-rating calibration points.
- `benchmarks/chesscom_real_games.json` — real Chess.com games with live
  Chess.com-reported accuracy values.
- `benchmarks/report.md` / `benchmarks/report.json` — generated comparison of
  every move classification, accuracy, performance rating, key moments, and
  explanations for discrepancies.

Unit tests:

```bash
python -m unittest discover -s tests -v
```

## Project Files

- `app.py` — FastAPI server, Stockfish MultiPV pipeline, response assembly
- `review_engine.py` — Expected Points, Classification V2, CAPS2, performance,
  tactical/sacrifice detection, phases
- `index.html` — Browser UI (board, charts, review summary, badges, key moments)
- `assets/review_engine.js` — Client-side Classification V2 / CAPS2 / Stockfish WASM bridge
- `assets/stockfish/` — Stockfish 19 Lite single-threaded WASM worker files
- `assets/opening.json` — FEN-to-opening-name lookup table
- `benchmarks/` — reference games, runner, and generated report
- `validate.py` — benchmark runner using the app pipeline
- `tests/` — deterministic unit tests
