# Chess.com-style Game Review Benchmark Report

Generated: 2026-12-25T13:39:35.599740+00:00

Engine: Stockfish depth 12, MultiPV 3, threads 2, hash 64 MB

## Curated reference suite

| Game | Plies | Move class match | White acc ref/ours/Δ | Black acc ref/ours/Δ | White perf ref/ours/Δ | Black perf ref/ours/Δ |
|---|---:|---:|---|---|---|---|

## Real Chess.com accuracy reference games

| Game | Plies | White acc ref/ours/Δ | Black acc ref/ours/Δ |
|---|---:|---|---|
| [morphy1984 vs Hikaru](https://www.chess.com/game/live/166910114456) | 40 | 84.34 / 83.2 / -1.14 | 96.33 / 97.5 / +1.17 |
| [Swiss_Fighter vs Hikaru](https://www.chess.com/game/live/167966251006) | 40 | 82.89 / 85.2 / +2.31 | 93.56 / 90.9 / -2.66 |
| [silentvacance vs Hikaru](https://www.chess.com/game/live/167970248404) | 37 | 85.33 / 86.4 / +1.07 | 93.4 / 93.3 / -0.1 |

Accuracy MAE vs live Chess.com: **1.41** points; mean signed bias: **+0.11**.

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
