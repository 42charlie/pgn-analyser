# Chess Game Reviewer

Local web app that analyzes PGN chess games with Stockfish and shows Chess.com-style
Game Review output: Expected Points move classifications (Brilliant, Great, Tricky,
Best, Excellent, Good, Book, Inaccuracy, Mistake, Miss, Blunder), CAPS2-style
accuracy, Game Performance Rating, opening names, key moments, phase grades,
suggested lines, and clock usage.

## Requirements

- Python 3.10+
- Stockfish at `/usr/games/stockfish` (override with `STOCKFISH_PATH`)
- `opening.json` opening book in the project root (loaded on startup)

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

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Serves `index.html` |
| `GET` | `/config` | Current default model/engine configuration |
| `POST` | `/analyze` | Queue a PGN for analysis (`{"pgn": "..."}`) |
| `GET` | `/results/{game_id}` | Poll analysis status and results |

Each position is analysed once with MultiPV; the played move is compared against
the engine's top recommendations on the rating-conditioned Expected Points scale.
The reviewer preserves the existing FastAPI/background-task pipeline.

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
- `opening.json` — FEN-to-opening-name lookup table
- `benchmarks/` — reference games, runner, and generated report
- `validate.py` — benchmark runner using the app pipeline
- `tests/` — deterministic unit tests
