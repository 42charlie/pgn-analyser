# Chess Game Reviewer

Local web app that analyzes PGN chess games with Stockfish and shows move-by-move
evaluations, classifications, accuracy, opening names, and clock usage.

## Requirements

- Python 3.10+
- Stockfish at `/usr/games/stockfish` (edit `STOCKFISH_PATH` in `app.py` if needed)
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

## Usage

1. Paste a PGN into the text box in the browser.
2. Start analysis.
3. Review the board, move list, evaluations, classifications, suggested lines,
   and time-management graph.

## API

| Method | Path | Description |
| --- | --- | --- |
| `GET` | `/` | Serves `index.html` |
| `POST` | `/analyze` | Queue a PGN for analysis (`{"pgn": "..."}`) |
| `GET` | `/results/{game_id}` | Poll analysis status and results |

Analysis runs in the background with Stockfish at depth 10 per position.

## Project Files

- `app.py` — FastAPI server and Stockfish analysis pipeline
- `index.html` — Browser UI (chessboard, charts, game review)
- `opening.json` — FEN-to-opening-name lookup table
- `07.json`, `*.pgn` — Sample/local data
