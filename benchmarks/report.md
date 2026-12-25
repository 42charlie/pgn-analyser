# Chess.com-style Game Review Benchmark Report

Generated: 2026-12-25T13:41:28.208351+00:00

Engine: Stockfish depth 10, MultiPV 3, threads 1, hash 64 MB

## Curated reference suite

| Game | Plies | Move class match | White acc ref/ours/Δ | Black acc ref/ours/Δ | White perf ref/ours/Δ | Black perf ref/ours/Δ |
|---|---:|---:|---|---|---|---|
| scholars_mate_1200.pgn | 7 | 5/7 | 92.0 / 92.6 / +0.6 | 30.0 / 35.1 / +5.1 | 1600 / 1702 / +102 | 200 / 100 / -100 |
| fools_mate_800.pgn | 4 | 3/4 | 25.0 / 20.4 / -4.6 | 98.0 / 100.0 / +2.0 | 200 / 100 / -100 | 1900 / 1643 / -257 |
| opera_game_1858.pgn | 33 | 15/33 | 97.0 / 90.8 / -6.2 | 65.0 / 87.6 / +22.6 | 2800 / 3110 / +310 | 900 / 1792 / +892 |
| endgame_kq_vs_k.pgn | 3 | 3/3 | 100.0 / 100.0 / +0.0 | 100.0 / 100.0 / +0.0 | 2180 / 2218 / +38 | 2180 / 2218 / +38 |

### scholars_mate_1200.pgn — discrepancies

- Ply 4 `Nc6`: expected **Book**, got **Good** (EP loss 0.023; local reason: ep_loss:0.0228). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 5 `Qh5`: expected **Book**, got **Tricky** (EP loss 0.052; local reason: tricky:unique_threat:mate). Likely cause: undocumented special-move rule / player-rating generosity (Brilliant/Great/Tricky/Miss).
- Key moments: expected plies [6], ours [3, 5, 6] (missing [], extra [3, 5]). Likely cause: key-moment selection depends on classification differences and Chess.com's undocumented key-move policy (first key move is usually the last book move).

### fools_mate_800.pgn — discrepancies

- Ply 2 `e5`: expected **Book**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Key moments: expected plies [3], ours [3, 4] (missing [], extra [4]). Likely cause: key-moment selection depends on classification differences and Chess.com's undocumented key-move policy (first key move is usually the last book move).

### opera_game_1858.pgn — discrepancies

- Ply 6 `Bg4`: expected **Book**, got **Good** (EP loss 0.034; local reason: ep_loss:0.0343). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 7 `dxe5`: expected **Book**, got **Excellent** (EP loss 0.019; local reason: ep_loss:0.0192). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 8 `Bxf3`: expected **Book**, got **Inaccuracy** (EP loss 0.075; local reason: ep_loss:0.0751). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 9 `Qxf3`: expected **Book**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 10 `dxe5`: expected **Book**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 11 `Bc4`: expected **Book**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 12 `Nf6`: expected **Book**, got **Good** (EP loss 0.043; local reason: ep_loss:0.0435). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 13 `Qb3`: expected **Book**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 14 `Qe7`: expected **Book**, got **Good** (EP loss 0.049; local reason: ep_loss:0.0492). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 15 `Nc3`: expected **Book**, got **Good** (EP loss 0.048; local reason: ep_loss:0.0478). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 16 `c6`: expected **Book**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 18 `b5`: expected **Blunder**, got **Inaccuracy** (EP loss 0.060; local reason: ep_loss:0.0596). Likely cause: ordinary Expected-Points ladder boundary, engine depth/MultiPV evaluation noise, or rating-dependent Expected Points curve.
- Ply 22 `Nbd7`: expected **Best**, got **Inaccuracy** (EP loss 0.064; local reason: ep_loss:0.0641). Likely cause: ordinary Expected-Points ladder boundary, engine depth/MultiPV evaluation noise, or rating-dependent Expected Points curve.
- Ply 23 `O-O-O`: expected **Excellent**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: ordinary Expected-Points ladder boundary, engine depth/MultiPV evaluation noise, or rating-dependent Expected Points curve.
- Ply 27 `Rd1`: expected **Great**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: undocumented special-move rule / player-rating generosity (Brilliant/Great/Tricky/Miss).
- Ply 28 `Qe6`: expected **Best**, got **Good** (EP loss 0.026; local reason: ep_loss:0.0265). Likely cause: ordinary Expected-Points ladder boundary, engine depth/MultiPV evaluation noise, or rating-dependent Expected Points curve.
- Ply 29 `Bxd7+`: expected **Best**, got **Blunder** (EP loss 0.208; local reason: ep_loss:0.2079). Likely cause: ordinary Expected-Points ladder boundary, engine depth/MultiPV evaluation noise, or rating-dependent Expected Points curve.
- Ply 31 `Qb8+`: expected **Brilliant**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: undocumented special-move rule / player-rating generosity (Brilliant/Great/Tricky/Miss).
- Black accuracy: reference 65.0, ours 87.6 (Δ +22.6, tolerance ±12.0). Likely cause: undocumented CAPS2 per-move/aggregation curve, engine depth/evaluation differences, or classification differences feeding accuracy.
- Black performance: reference 900, ours 1792 (Δ +892, tolerance ±450.0). Likely cause: undocumented Chess.com Game Rating expected-accuracy curve and own-rating anchoring; downstream of accuracy.
- Key moments: expected plies [18, 19, 25, 27, 31], ours [5, 19, 25, 29] (missing [18, 27, 31], extra [5, 29]). Likely cause: key-moment selection depends on classification differences and Chess.com's undocumented key-move policy (first key move is usually the last book move).

### endgame_kq_vs_k.pgn — discrepancies

No discrepancies outside tolerances.


## Real Chess.com accuracy reference games

| Game | Plies | White acc ref/ours/Δ | Black acc ref/ours/Δ |
|---|---:|---|---|
| [morphy1984 vs Hikaru](https://www.chess.com/game/live/166910114456) | 40 | 84.34 / 84.7 / +0.36 | 96.33 / 98.4 / +2.07 |
| [Swiss_Fighter vs Hikaru](https://www.chess.com/game/live/167966251006) | 40 | 82.89 / 83.0 / +0.11 | 93.56 / 92.8 / -0.76 |
| [silentvacance vs Hikaru](https://www.chess.com/game/live/167970248404) | 37 | 85.33 / 86.3 / +0.97 | 93.4 / 94.1 / +0.7 |

Accuracy MAE vs live Chess.com: **0.83** points; mean signed bias: **+0.57**.

### morphy1984 vs Hikaru — discrepancies

Accuracy within ±10 points; no large discrepancy.


### Swiss_Fighter vs Hikaru — discrepancies

Accuracy within ±10 points; no large discrepancy.


### silentvacance vs Hikaru — discrepancies

Accuracy within ±10 points; no large discrepancy.


## Why differences remain

- Chess.com does not publish the exact Expected Points curve by rating, the CAPS2 formula/aggregation, or the Game Rating expected-accuracy curve. Local coefficients are configurable and calibrated to the published CAPS2 distribution and documented Game Rating examples.
- Brilliant, Great, Tricky and Miss use undocumented rating-dependent rules; local implementations follow the public descriptions and are deterministic, but thresholds may differ from Chess.com.
- Chess.com's opening book is proprietary; the local ECO FEN book has different coverage, affecting Book labels and key moments.
- Stockfish version/depth and MultiPV affect close evaluation ties and therefore occasional classification/accuracy differences.
