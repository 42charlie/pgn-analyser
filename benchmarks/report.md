# Chess.com-style Game Review Benchmark Report

Generated: 2026-12-25T16:16:27.378786+00:00

Engine: Stockfish depth 10, MultiPV 3, threads 1, hash 64 MB

## Curated reference suite

| Game | Plies | Move class match | White acc ref/ours/Δ | Black acc ref/ours/Δ | White perf ref/ours/Δ | Black perf ref/ours/Δ |
|---|---:|---:|---|---|---|---|
| scholars_mate_1200.pgn | 7 | 5/7 | 92.0 / 94.6 / +2.6 | 30.0 / 36.2 / +6.2 | 1600 / 1771 / +171 | 200 / 100 / -100 |
| fools_mate_800.pgn | 4 | 3/4 | 25.0 / 21.3 / -3.7 | 98.0 / 100.0 / +2.0 | 200 / 100 / -100 | 1900 / 1643 / -257 |
| opera_game_1858.pgn | 33 | 14/33 | 97.0 / 91.5 / -5.5 | 65.0 / 81.7 / +16.7 | 2800 / 3134 / +334 | 900 / 1589 / +689 |
| endgame_kq_vs_k.pgn | 3 | 3/3 | 100.0 / 100.0 / +0.0 | 100.0 / 100.0 / +0.0 | 2180 / 2218 / +38 | 2180 / 2218 / +38 |

### scholars_mate_1200.pgn — discrepancies

- Ply 4 `Nc6`: expected **Book**, got **Excellent** (EP loss 0.007; local reason: ep_loss:0.0074). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 5 `Qh5`: expected **Book**, got **Tricky** (EP loss 0.037; local reason: tricky:unique_threat:mate). Likely cause: undocumented special-move rule / player-rating generosity (Brilliant/Great/Tricky/Miss).
- Key moments: expected plies [6], ours [3, 5, 6] (missing [], extra [3, 5]). Likely cause: key-moment selection depends on classification differences and Chess.com's undocumented key-move policy (first key move is usually the last book move).

### fools_mate_800.pgn — discrepancies

- Ply 2 `e5`: expected **Book**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Key moments: expected plies [3], ours [3, 4] (missing [], extra [4]). Likely cause: key-moment selection depends on classification differences and Chess.com's undocumented key-move policy (first key move is usually the last book move).

### opera_game_1858.pgn — discrepancies

- Ply 6 `Bg4`: expected **Book**, got **Inaccuracy** (EP loss 0.066; local reason: ep_loss:0.0661). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 7 `dxe5`: expected **Book**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 8 `Bxf3`: expected **Book**, got **Inaccuracy** (EP loss 0.052; local reason: ep_loss:0.0523). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 9 `Qxf3`: expected **Book**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 10 `dxe5`: expected **Book**, got **Excellent** (EP loss 0.019; local reason: ep_loss:0.0192). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 11 `Bc4`: expected **Book**, got **Tricky** (EP loss 0.050; local reason: tricky:unique_threat:mate). Likely cause: undocumented special-move rule / player-rating generosity (Brilliant/Great/Tricky/Miss).
- Ply 12 `Nf6`: expected **Book**, got **Inaccuracy** (EP loss 0.069; local reason: ep_loss:0.0690). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 13 `Qb3`: expected **Book**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 14 `Qe7`: expected **Book**, got **Good** (EP loss 0.048; local reason: ep_loss:0.0481). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 15 `Nc3`: expected **Book**, got **Good** (EP loss 0.040; local reason: ep_loss:0.0403). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 16 `c6`: expected **Book**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: opening-book coverage differs from Chess.com's proprietary book (local ECO FEN book).
- Ply 18 `b5`: expected **Blunder**, got **Mistake** (EP loss 0.124; local reason: ep_loss:0.1242). Likely cause: ordinary Expected-Points ladder boundary, engine depth/MultiPV evaluation noise, or rating-dependent Expected Points curve.
- Ply 20 `cxb5`: expected **Best**, got **Good** (EP loss 0.050; local reason: ep_loss:0.0497). Likely cause: ordinary Expected-Points ladder boundary, engine depth/MultiPV evaluation noise, or rating-dependent Expected Points curve.
- Ply 22 `Nbd7`: expected **Best**, got **Inaccuracy** (EP loss 0.078; local reason: ep_loss:0.0778). Likely cause: ordinary Expected-Points ladder boundary, engine depth/MultiPV evaluation noise, or rating-dependent Expected Points curve.
- Ply 23 `O-O-O`: expected **Excellent**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: ordinary Expected-Points ladder boundary, engine depth/MultiPV evaluation noise, or rating-dependent Expected Points curve.
- Ply 27 `Rd1`: expected **Great**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: undocumented special-move rule / player-rating generosity (Brilliant/Great/Tricky/Miss).
- Ply 28 `Qe6`: expected **Best**, got **Good** (EP loss 0.032; local reason: ep_loss:0.0316). Likely cause: ordinary Expected-Points ladder boundary, engine depth/MultiPV evaluation noise, or rating-dependent Expected Points curve.
- Ply 29 `Bxd7+`: expected **Best**, got **Mistake** (EP loss 0.161; local reason: ep_loss:0.1608). Likely cause: ordinary Expected-Points ladder boundary, engine depth/MultiPV evaluation noise, or rating-dependent Expected Points curve.
- Ply 31 `Qb8+`: expected **Brilliant**, got **Best** (EP loss 0.000; local reason: ep_loss:0.0000). Likely cause: undocumented special-move rule / player-rating generosity (Brilliant/Great/Tricky/Miss).
- Black accuracy: reference 65.0, ours 81.7 (Δ +16.7, tolerance ±12.0). Likely cause: undocumented CAPS2 per-move/aggregation curve, engine depth/evaluation differences, or classification differences feeding accuracy.
- Black performance: reference 900, ours 1589 (Δ +689, tolerance ±450.0). Likely cause: undocumented Chess.com Game Rating expected-accuracy curve and own-rating anchoring; downstream of accuracy.
- Key moments: expected plies [18, 19, 25, 27, 31], ours [5, 11, 18, 19, 25, 29] (missing [27, 31], extra [5, 11, 29]). Likely cause: key-moment selection depends on classification differences and Chess.com's undocumented key-move policy (first key move is usually the last book move).

### endgame_kq_vs_k.pgn — discrepancies

No discrepancies outside tolerances.


## Real Chess.com accuracy reference games

| Game | Plies | White acc ref/ours/Δ | Black acc ref/ours/Δ |
|---|---:|---|---|
| [morphy1984 vs Hikaru](https://www.chess.com/game/live/166910114456) | 40 | 84.34 / 82.2 / -2.14 | 96.33 / 97.1 / +0.77 |
| [Swiss_Fighter vs Hikaru](https://www.chess.com/game/live/167966251006) | 40 | 82.89 / 81.3 / -1.59 | 93.56 / 92.5 / -1.06 |
| [silentvacance vs Hikaru](https://www.chess.com/game/live/167970248404) | 37 | 85.33 / 87.8 / +2.47 | 93.4 / 95.9 / +2.5 |

Accuracy MAE vs live Chess.com: **1.76** points; mean signed bias: **+0.16**.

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
