# Benchmark Suite

## Curated reference games (`reference.json`)

- `scholars_mate_1200.pgn`, `fools_mate_800.pgn`, `opera_game_1858.pgn`,
  `endgame_kq_vs_k.pgn` with expected classifications, accuracy bands,
  performance-rating bands, and key moments.
- Reference labels follow Chess.com's published Classification V2
  expected-points cutoffs and public Help Center definitions. Special labels
  and accuracy/performance targets are curated targets, not scraped proprietary
  Chess.com output.
- `metadata.documented_calibration_points` records the two public Chess.com
  Game Rating examples used to calibrate `review_engine.performance_rating`.

Run:

```bash
python validate.py --depth 12
```

Outputs: `report.md` and `report.json`.

## Real Chess.com accuracy reference games (`chesscom_real_games.json`)

- Three real Chess.com blitz games with live Chess.com-reported Game Review
  accuracy values, sourced from the public archive reference set at
  `https://github.com/SikamikanikoBG/patzer/blob/main/server/scripts/benchmark-games.json`.
- Chess.com does not expose move-by-move classifications, key moments, or
  performance ratings for these games through its public API, so this suite
  validates accuracy directly and reports local classifications/key moments
  informationally.

Run:

```bash
python benchmarks/run_benchmark.py --suite real --depth 12 \
  --output-json benchmarks/real_games_report.json \
  --output-md benchmarks/real_games_report.md
```

## Discrepancy categories

`report.md` explains each discrepancy as one of:

1. **Opening-book coverage** — Chess.com's proprietary book vs local
   `opening.json` ECO FEN lookup.
2. **Undocumented special-move rules** — Brilliant/Great/Tricky/Miss thresholds
   and player-rating generosity.
3. **Undocumented CAPS2 / Expected Points / Game Rating curves** — local
   coefficients are configurable and calibrated to published distribution and
   documented examples.
4. **Engine version/depth/MultiPV** — close evaluation ties can cross a
   classification boundary.
