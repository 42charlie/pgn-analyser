#!/usr/bin/env python3
"""Benchmark suite runner for the Chess.com-style Game Review engine.

Compares the local implementation against:
1. Curated reference games in ``benchmarks/reference.json`` (expected
   classifications, accuracy bands, performance bands, key moments).
2. Real Chess.com games with live Chess.com-reported accuracy values in
   ``benchmarks/chesscom_real_games.json``.

Writes ``benchmarks/report.json`` and ``benchmarks/report.md`` with every
move classification comparison, accuracy/performance deltas, key-moment
differences, and an explanation of likely discrepancy sources.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app as review_app  # noqa: E402

BENCH_DIR = Path(__file__).resolve().parent


def run_pgn_analysis(pgn: str, config: dict) -> dict:
    """Run a PGN through the canonical FastAPI/app reviewer pipeline."""
    game_id = "bench"
    asyncio.run(review_app.run_analysis(game_id, pgn, config))
    result = review_app.analysis_results.get(game_id, {})
    if result.get("status") != "completed":
        raise RuntimeError(result.get("error", "analysis failed"))
    return result


def explain_classification_diff(expected: str, got: str, ply: int) -> str:
    special = {"Brilliant", "Great", "Tricky", "Miss"}
    if expected in special or got in special:
        return (
            "undocumented special-move rule / player-rating generosity "
            "(Brilliant/Great/Tricky/Miss)"
        )
    if expected == "Book" or got == "Book":
        return (
            "opening-book coverage differs from Chess.com's proprietary book "
            "(local ECO FEN book)"
        )
    return (
        "ordinary Expected-Points ladder boundary, engine depth/MultiPV "
        "evaluation noise, or rating-dependent Expected Points curve"
    )


def compare_curated(
    pgn_path: Path,
    ref: dict,
    config: dict,
) -> dict:
    pgn = pgn_path.read_text(encoding="utf-8")
    result = run_pgn_analysis(pgn, config)
    summary = result["summary"]
    moves = result["moves"]
    discrepancies: list[dict] = []

    # 1. Every move classification.
    expected_classes = ref.get("expected_classifications", {})
    move_comparisons = []
    for m in moves:
        ply_key = str(m["ply"])
        expected = expected_classes.get(ply_key)
        got = m["classification"]
        match = None if expected is None else (expected == got)
        explanation = None
        if expected is not None and not match:
            explanation = explain_classification_diff(expected, got, m["ply"])
            discrepancies.append(
                {
                    "type": "classification",
                    "ply": m["ply"],
                    "san": m["san"],
                    "expected": expected,
                    "got": got,
                    "reason": explanation,
                    "ep_loss": m["ep_loss"],
                    "classification_reason": m.get("classification_reason", (m.get("reasons") or [""])[-1]),
                }
            )
        move_comparisons.append(
            {
                "ply": m["ply"],
                "san": m["san"],
                "turn": m["turn"],
                "expected": expected,
                "got": got,
                "match": match,
                "base": m["base_classification"],
                "ep_loss": m["ep_loss"],
                "move_accuracy": m["move_accuracy"],
                "classification_reason": m.get("classification_reason", (m.get("reasons") or [""])[-1]),
                "explanation": explanation,
            }
        )

    # 2. Accuracy.
    acc_ref = ref.get("reference_accuracy", {})
    acc_tol = float(acc_ref.get("tolerance", 10.0))
    accuracy_comparisons = {}
    for color in ("white", "black"):
        ref_val = acc_ref.get(color)
        got_val = summary[f"{color}_accuracy"]
        delta = None if ref_val is None else round(got_val - ref_val, 2)
        within = None if delta is None else abs(delta) <= acc_tol
        accuracy_comparisons[color] = {
            "reference": ref_val,
            "ours": got_val,
            "delta": delta,
            "tolerance": acc_tol,
            "within_tolerance": within,
        }
        if ref_val is not None and not within:
            discrepancies.append(
                {
                    "type": "accuracy",
                    "side": color,
                    "reference": ref_val,
                    "ours": got_val,
                    "delta": delta,
                    "tolerance": acc_tol,
                    "reason": (
                        "undocumented CAPS2 per-move/aggregation curve, engine "
                        "depth/evaluation differences, or classification "
                        "differences feeding accuracy"
                    ),
                }
            )

    # 3. Performance / Game Rating.
    perf_ref = ref.get("reference_performance", {})
    perf_tol = float(perf_ref.get("tolerance", 400))
    performance_comparisons = {}
    for color in ("white", "black"):
        ref_val = perf_ref.get(color)
        got_val = summary[f"{color}_performance"]
        delta = None if ref_val is None else got_val - ref_val
        within = None if delta is None else abs(delta) <= perf_tol
        performance_comparisons[color] = {
            "reference": ref_val,
            "ours": got_val,
            "delta": delta,
            "tolerance": perf_tol,
            "within_tolerance": within,
        }
        if ref_val is not None and not within:
            discrepancies.append(
                {
                    "type": "performance",
                    "side": color,
                    "reference": ref_val,
                    "ours": got_val,
                    "delta": delta,
                    "tolerance": perf_tol,
                    "reason": (
                        "undocumented Chess.com Game Rating expected-accuracy "
                        "curve and own-rating anchoring; downstream of accuracy"
                    ),
                }
            )

    # 4. Key moments.
    expected_km = sorted(ref.get("expected_key_moments", []))
    our_km = sorted({km["ply"] for km in summary.get("key_moments", [])})
    missing_km = sorted(set(expected_km) - set(our_km))
    extra_km = sorted(set(our_km) - set(expected_km))
    if missing_km or extra_km:
        discrepancies.append(
            {
                "type": "key_moments",
                "expected": expected_km,
                "ours": our_km,
                "missing": missing_km,
                "extra": extra_km,
                "reason": (
                    "key-moment selection depends on classification differences "
                    "and Chess.com's undocumented key-move policy (first key "
                    "move is usually the last book move)"
                ),
            }
        )

    return {
        "game": pgn_path.name,
        "source": "curated reference",
        "plies": len(moves),
        "move_comparisons": move_comparisons,
        "classification_matches": sum(
            1 for c in move_comparisons if c["match"] is True
        ),
        "classification_total": sum(
            1 for c in move_comparisons if c["match"] is not None
        ),
        "accuracy": accuracy_comparisons,
        "performance": performance_comparisons,
        "key_moments": {
            "expected": expected_km,
            "ours": our_km,
            "missing": missing_km,
            "extra": extra_km,
        },
        "discrepancies": discrepancies,
        "summary": summary,
    }


def compare_real_game(game: dict, config: dict) -> dict:
    result = run_pgn_analysis(game["pgn"], config)
    summary = result["summary"]
    moves = result["moves"]
    accuracy = {}
    discrepancies = []
    for color, ref_key in (
        ("white", "ref_accuracy_white"),
        ("black", "ref_accuracy_black"),
    ):
        ref_val = float(game[ref_key])
        got_val = summary[f"{color}_accuracy"]
        delta = round(got_val - ref_val, 2)
        accuracy[color] = {
            "reference": ref_val,
            "ours": got_val,
            "delta": delta,
        }
        if abs(delta) > 10.0:
            discrepancies.append(
                {
                    "type": "accuracy",
                    "side": color,
                    "reference": ref_val,
                    "ours": got_val,
                    "delta": delta,
                    "reason": (
                        "undocumented CAPS2 curve/aggregation, engine depth "
                        f"({config['depth']}) and Stockfish version, or "
                        "classification differences"
                    ),
                }
            )
    return {
        "game": game["url"],
        "white": game["white_username"],
        "black": game["black_username"],
        "white_rating": game["white_rating"],
        "black_rating": game["black_rating"],
        "plies": len(moves),
        "accuracy": accuracy,
        "white_performance": summary["white_performance"],
        "black_performance": summary["black_performance"],
        "classification_counts": {
            "white": summary.get("white_classifications", {}),
            "black": summary.get("black_classifications", {}),
        },
        "key_moments": summary.get("key_moments", []),
        "move_classifications": [
            {
                "ply": m["ply"],
                "san": m["san"],
                "classification": m["classification"],
                "base": m["base_classification"],
                "ep_loss": m["ep_loss"],
                "classification_reason": m.get(
                    "classification_reason",
                    (m.get("reasons") or [""])[-1],
                ),
            }
            for m in moves
        ],
        "discrepancies": discrepancies,
    }


def render_markdown(report: dict) -> str:
    lines: list[str] = []
    lines.append("# Chess.com-style Game Review Benchmark Report\n")
    lines.append(f"Generated: {report['generated_at']}\n")
    eng = report["config"]
    lines.append(
        f"Engine: Stockfish depth {eng['depth']}, MultiPV {eng['multipv']}, "
        f"threads {eng['threads']}, hash {eng['hash_mb']} MB\n"
    )
    lines.append("## Curated reference suite\n")
    lines.append(
        "| Game | Plies | Move class match | White acc ref/ours/Δ | "
        "Black acc ref/ours/Δ | White perf ref/ours/Δ | Black perf ref/ours/Δ |"
    )
    lines.append("|---|---:|---:|---|---|---|---|")
    for g in report["curated"]:
        acc = g["accuracy"]
        perf = g["performance"]

        def fmt(d, key):
            if d[key]["reference"] is None:
                return "n/a"
            return f"{d[key]['reference']} / {d[key]['ours']} / {d[key]['delta']:+}"

        lines.append(
            f"| {g['game']} | {g['plies']} | "
            f"{g['classification_matches']}/{g['classification_total']} | "
            f"{fmt(acc, 'white')} | {fmt(acc, 'black')} | "
            f"{fmt(perf, 'white')} | {fmt(perf, 'black')} |"
        )
    lines.append("")
    for g in report["curated"]:
        lines.append(f"### {g['game']} — discrepancies\n")
        if not g["discrepancies"]:
            lines.append("No discrepancies outside tolerances.\n")
        for d in g["discrepancies"]:
            if d["type"] == "classification":
                lines.append(
                    f"- Ply {d['ply']} `{d['san']}`: expected **{d['expected']}**, "
                    f"got **{d['got']}** (EP loss {d['ep_loss']:.3f}; "
                    f"local reason: {d['classification_reason']}). "
                    f"Likely cause: {d['reason']}."
                )
            elif d["type"] == "accuracy":
                lines.append(
                    f"- {d['side'].title()} accuracy: reference {d['reference']}, "
                    f"ours {d['ours']} (Δ {d['delta']:+}, tolerance ±{d['tolerance']}). "
                    f"Likely cause: {d['reason']}."
                )
            elif d["type"] == "performance":
                lines.append(
                    f"- {d['side'].title()} performance: reference {d['reference']}, "
                    f"ours {d['ours']} (Δ {d['delta']:+}, tolerance ±{d['tolerance']}). "
                    f"Likely cause: {d['reason']}."
                )
            elif d["type"] == "key_moments":
                lines.append(
                    f"- Key moments: expected plies {d['expected']}, ours {d['ours']} "
                    f"(missing {d['missing']}, extra {d['extra']}). "
                    f"Likely cause: {d['reason']}."
                )
        lines.append("")

    if report.get("real_games"):
        lines.append("## Real Chess.com accuracy reference games\n")
        lines.append(
            "| Game | Plies | White acc ref/ours/Δ | Black acc ref/ours/Δ |"
        )
        lines.append("|---|---:|---|---|")
        for g in report["real_games"]:
            w = g["accuracy"]["white"]
            b = g["accuracy"]["black"]
            lines.append(
                f"| [{g['white']} vs {g['black']}]({g['game']}) | {g['plies']} | "
                f"{w['reference']} / {w['ours']} / {w['delta']:+} | "
                f"{b['reference']} / {b['ours']} / {b['delta']:+} |"
            )
        lines.append("")
        deltas = [
            g["accuracy"][c]["delta"]
            for g in report["real_games"]
            for c in ("white", "black")
        ]
        if deltas:
            mae = sum(abs(x) for x in deltas) / len(deltas)
            bias = sum(deltas) / len(deltas)
            lines.append(
                f"Accuracy MAE vs live Chess.com: **{mae:.2f}** points; "
                f"mean signed bias: **{bias:+.2f}**.\n"
            )
        for g in report["real_games"]:
            lines.append(f"### {g['white']} vs {g['black']} — discrepancies\n")
            if not g["discrepancies"]:
                lines.append("Accuracy within ±10 points; no large discrepancy.\n")
            for d in g["discrepancies"]:
                lines.append(
                    f"- {d['side'].title()} accuracy: reference {d['reference']}, "
                    f"ours {d['ours']} (Δ {d['delta']:+}). Likely cause: {d['reason']}."
                )
            lines.append("")

    lines.append("## Why differences remain\n")
    lines.append(
        "- Chess.com does not publish the exact Expected Points curve by rating, "
        "the CAPS2 formula/aggregation, or the Game Rating expected-accuracy "
        "curve. Local coefficients are configurable and calibrated to the "
        "published CAPS2 distribution and documented Game Rating examples.\n"
        "- Brilliant, Great, Tricky and Miss use undocumented rating-dependent "
        "rules; local implementations follow the public descriptions and are "
        "deterministic, but thresholds may differ from Chess.com.\n"
        "- Chess.com's opening book is proprietary; the local ECO FEN book has "
        "different coverage, affecting Book labels and key moments.\n"
        "- Stockfish version/depth and MultiPV affect close evaluation ties and "
        "therefore occasional classification/accuracy differences.\n"
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--depth", type=int, default=10)
    parser.add_argument("--multipv", type=int, default=3)
    parser.add_argument("--threads", type=int, default=2)
    parser.add_argument("--hash", type=int, default=64)
    parser.add_argument("--suite", choices=["curated", "real", "all"], default="all")
    parser.add_argument("--limit-real", type=int, default=None)
    parser.add_argument("--output-json", default=str(BENCH_DIR / "report.json"))
    parser.add_argument("--output-md", default=str(BENCH_DIR / "report.md"))
    args = parser.parse_args()

    config = {
        "depth": args.depth,
        "multipv": args.multipv,
        "threads": args.threads,
        "hash_mb": args.hash,
    }

    report: dict = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "config": {
            "depth": args.depth,
            "multipv": args.multipv,
            "threads": args.threads,
            "hash_mb": args.hash,
        },
        "curated": [],
        "real_games": [],
    }

    if args.suite in ("curated", "all"):
        ref_path = BENCH_DIR / "reference.json"
        if ref_path.exists():
            refs = json.loads(ref_path.read_text(encoding="utf-8"))
            for pgn_name, ref in refs.get("games", {}).items():
                pgn_path = BENCH_DIR / pgn_name
                if not pgn_path.exists():
                    continue
                print(f"[curated] {pgn_name} ...", flush=True)
                report["curated"].append(compare_curated(pgn_path, ref, config))

    if args.suite in ("real", "all"):
        real_path = BENCH_DIR / "chesscom_real_games.json"
        if real_path.exists():
            data = json.loads(real_path.read_text(encoding="utf-8"))
            games = data.get("games", [])
            if args.limit_real:
                games = games[: args.limit_real]
            for i, game in enumerate(games, 1):
                print(
                    f"[real {i}/{len(games)}] "
                    f"{game['white_username']} vs {game['black_username']} ...",
                    flush=True,
                )
                report["real_games"].append(compare_real_game(game, config))

    json_path = Path(args.output_json)
    md_path = Path(args.output_md)
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    md_path.write_text(render_markdown(report), encoding="utf-8")
    print(f"Wrote {json_path} and {md_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
