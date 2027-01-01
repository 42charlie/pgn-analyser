# ChessCheck

Free Chess.com-style PGN game review that runs entirely in the browser.

- Stockfish 19 Lite single-threaded WASM Web Worker (`assets/stockfish/`)
- Expected Points / Classification V2 (Brilliant, Great, Best, Excellent, Good,
  Book, Inaccuracy, Mistake, Miss, Blunder)
- CAPS2-style accuracy, Game Performance Rating, phase accuracy, key moments
- Local dark board/pieces theme, move icons, sounds, opening book, favicons
- Fully local JS/CSS dependencies (no external CDN runtime required)

## Run locally

```bash
python -m venv venv
source venv/bin/activate
pip install fastapi uvicorn
python app.py
```

Open <http://127.0.0.1:8001/>. The browser performs all analysis locally with
Stockfish WASM; no server-side Stockfish binary is required.

## Cloudflare Pages

```bash
make sync
```

This copies `index.html`, `robots.txt`, `sitemap.xml`, and `assets/` into
`public/` using one-way overwrite. Use `public` as the Cloudflare Pages output
directory (build command: `make sync`). Update the canonical/sitemap domain in
`index.html`, `robots.txt`, and `sitemap.xml` when using a custom domain.

## Project Files

- `app.py` — minimal FastAPI static server for local development
- `index.html` — browser UI
- `assets/review_engine.js` — client-side review model + Stockfish WASM bridge
- `assets/stockfish/` — Stockfish 19 Lite single-threaded WASM worker files
- `assets/opening.json` — opening book generated from `lichess-org/chess-openings` (CC0)
- `assets/moves/` — move classification SVG icons
- `assets/themes/` — board/piece theme sets, local sounds, and theme CSS (Glass default)
- `assets/vendor/` — pinned local jQuery, chess.js, chessboard.js, Chart.js
- `assets/app.css` — compiled Tailwind CSS
- `assets/` — favicons, manifest, logo, and `og-image.png`
- `robots.txt` / `sitemap.xml` — SEO files copied by `make sync`
- `Makefile` — `make sync` static export for Cloudflare Pages
