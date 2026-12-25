#!/usr/bin/env python3
"""Run the local Game Review benchmark suite against reference results.

Usage:
    python validate.py [--depth 10] [--multipv 3] [--out benchmarks/report.json]
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import uuid

import app
from review_engine import performance_rating

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BENCH_DIR = os.path.join(BASE_DIR, "benchmarks")


def explain_classification_diff(expected: str, actual: str) -> str:
    specials = {"Brilliant", "Great", "Tricky", "Miss"}
    if expected == "Book" or actual == "Book":
        return (
            "Opening-book coverage difference: Chess.com uses a proprietary opening book; "
            "the local reviewer uses opening.json and its book ply window."
        )
    if expected in specials or actual in specials:
        return (
            "Special-move rule difference: Chess.com does not publish the exact "
            "Brilliant/Great/Tricky/Miss rules; the local implementation uses documented "
            "qualitative rules plus rating-adjusted thresholds and tactical motif detection."
        )
    return (
        "Ordinary Classification V2 boundary difference: the per-rating Expected Points "
        "curve is undocumented, and engine version/depth or top-move ties can move a move "
        "across a 0.02/0.05/0.10/0.20 expected-points boundary."
    )


async def run_benchmarks(depth: int, multipv: int, threads: int) -> dict:
    with open(os.path.join(BENCH_DIR, "reference.json"), "r", encoding="utf-8") as f:
        reference = json.load(f)

    report = {
        "engine": {"depth": depth, "multipv": multipv, "threads": threads},
        "calibration": [],
        "games": {},
        "totals": {
            "moves_compared": 0,
            "classification_matches": 0,
            "classification_mismatches": 0,
            "accuracy_checks": 0,
            "accuracy_within_tolerance": 0,
            "performance_checks": 0,
            "performance_within_tolerance": 0,
            "key_moment_checks": 0,
            "key_moment_matches": 0,
        },
    }

    # Documented performance-rating calibration examples
    for point in reference.get("metadata", {}).get("documented_calibration_points", []):
        computed = performance_rating(point["accuracy"], point["rating"])
        diff = computed - point["chesscom_performance"]
        report["calibration"].append({
            "label": point["label"],
            "rating": point["rating"],
            "accuracy": point["accuracy"],
            "chesscom_performance": point["chesscom_performance"],
            "computed_performance": computed,
            "diff": diff,
            "within_250": abs(diff) <= 250,
        })

    for filename, ref in reference["games"].items():
        pgn_path = os.path.join(BENCH_DIR, filename)
        with open(pgn_path, "r", encoding="utf-8") as f:
            pgn = f.read()

        game_id = "bench-" + str(uuid.uuid4())[:8]
        await app.run_analysis(game_id, pgn, {
            "depth": depth,
            "multipv": multipv,
            "threads": threads,
        })
        result = app.analysis_results.get(game_id, {})
        if result.get("status") != "completed":
            report["games"][filename] = {
                "status": "failed",
                "error": result.get("error", "unknown"),
            }
            continue

        summary = result["summary"]
        moves = result["moves"]
        move_by_ply = {m["ply"]: m for m in moves}

        game_report = {
            "status": "completed",
            "summary": {
                "white_accuracy": summary["white_accuracy"],
                "black_accuracy": summary["black_accuracy"],
                "white_performance": summary["white_performance"],
                "black_performance": summary["black_performance"],
                "opening": summary["opening"],
                "white_classifications": summary["white_classifications"],
                "black_classifications": summary["black_classifications"],
                "white_phase": summary["white_phase"],
                "black_phase": summary["black_phase"],
            },
            "classifications": [],
            "classification_mismatches": [],
            "accuracy": {},
            "performance": {},
            "key_moments": {},
        }

        # 1. Compare every move classification
        for ply_str, expected in sorted(ref.get("expected_classifications", {}).items(), key=lambda kv: int(kv[0])):
            ply = int(ply_str)
            report["totals"]["moves_compared"] += 1
            move = move_by_ply.get(ply)
            actual = move["classification"] if move else "MISSING"
            match = actual == expected
            if match:
                report["totals"]["classification_matches"] += 1
            else:
                report["totals"]["classification_mismatches"] += 1
                game_report["classification_mismatches"].append({
                    "ply": ply,
                    "san": move["san"] if move else "?",
                    "expected": expected,
                    "actual": actual,
                    "ep_loss": move.get("ep_loss") if move else None,
                    "base_classification": move.get("base_classification") if move else None,
                    "reasons": move.get("reasons") if move else None,
                    "explanation": explain_classification_diff(expected, actual),
                })
            game_report["classifications"].append({
                "ply": ply,
                "san": move["san"] if move else "?",
                "expected": expected,
                "actual": actual,
                "match": match,
            })

        # 2. Accuracy
        ref_acc = ref.get("reference_accuracy", {})
        tol = ref_acc.get("tolerance", 10.0)
        for color in ("white", "black"):
            actual_acc = summary[f"{color}_accuracy"]
            expected_acc = ref_acc.get(color)
            if expected_acc is None:
                continue
            diff = round(actual_acc - expected_acc, 1)
            within = abs(diff) <= tol
            report["totals"]["accuracy_checks"] += 1
            if within:
                report["totals"]["accuracy_within_tolerance"] += 1
            game_report["accuracy"][color] = {
                "reference": expected_acc,
                "actual": actual_acc,
                "diff": diff,
                "tolerance": tol,
                "within_tolerance": within,
                "explanation": (
                    "CAPS2 formula is unpublished; local score uses expected-points-loss "
                    "geometric mean with rating-conditioned Expected Points. Difference may "
                    "also come from engine version/depth and opening-book coverage."
                ) if not within else None,
            }

        # 3. Performance rating
        ref_perf = ref.get("reference_performance", {})
        tol_p = ref_perf.get("tolerance", 350)
        for color in ("white", "black"):
            actual_perf = summary[f"{color}_performance"]
            expected_perf = ref_perf.get(color)
            if expected_perf is None:
                continue
            diff = actual_perf - expected_perf
            within = abs(diff) <= tol_p
            report["totals"]["performance_checks"] += 1
            if within:
                report["totals"]["performance_within_tolerance"] += 1
            game_report["performance"][color] = {
                "reference": expected_perf,
                "actual": actual_perf,
                "diff": diff,
                "tolerance": tol_p,
                "within_tolerance": within,
                "explanation": (
                    "Performance/Game Rating mapping is unpublished and depends on player "
                    "rating; local model is anchored to Chess.com's public Help Center examples."
                ) if not within else None,
            }

        # 4. Key moments
        expected_km = set(ref.get("expected_key_moments", []))
        actual_km = {
            m["ply"] for m in summary.get("key_moments", [])
            if m.get("reason") != "last_book_move"
        }
        report["totals"]["key_moment_checks"] += len(expected_km)
        matched = len(expected_km & actual_km)
        report["totals"]["key_moment_matches"] += matched
        game_report["key_moments"] = {
            "expected": sorted(expected_km),
            "actual": sorted(actual_km),
            "matched": sorted(expected_km & actual_km),
            "missing": sorted(expected_km - actual_km),
            "extra": sorted(actual_km - expected_km),
            "explanation": (
                "Special-move key moments depend on Chess.com's unpublished Brilliant/Great/"
                "Tricky/Miss rules and rating adjustment."
            ) if expected_km != actual_km else None,
        }

        report["games"][filename] = game_report

    return report


def write_markdown(report: dict, path: str):
    t = report["totals"]
    lines = []
    lines.append("# Game Review Benchmark Report\n")
    lines.append(f"Engine settings: depth={report['engine']['depth']}, "
                 f"MultiPV={report['engine']['multipv']}, threads={report['engine']['threads']}\n")
    lines.append("## Totals\n")
    lines.append(f"- Move classifications: {t['classification_matches']}/{t['moves_compared']} matched "
                 f"({t['classification_mismatches']} mismatches)")
    lines.append(f"- Accuracy within tolerance: {t['accuracy_within_tolerance']}/{t['accuracy_checks']}")
    lines.append(f"- Performance rating within tolerance: {t['performance_within_tolerance']}/{t['performance_checks']}")
    lines.append(f"- Key moments matched: {t['key_moment_matches']}/{t['key_moment_checks']}\n")

    if report.get("calibration"):
        lines.append("## Documented performance-rating calibration\n")
        lines.append("| Example | Rating | Accuracy | Chess.com | Local | Diff |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: |")
        for c in report["calibration"]:
            lines.append(f"| {c['label']} | {c['rating']} | {c['accuracy']} | "
                         f"{c['chesscom_performance']} | {c['computed_performance']} | {c['diff']:+d} |")
        lines.append("")

    for filename, g in report["games"].items():
        lines.append(f"## {filename}\n")
        if g.get("status") != "completed":
            lines.append(f"FAILED: {g.get('error')}\n")
            continue
        s = g["summary"]
        lines.append(f"- Accuracy: White {s['white_accuracy']} / Black {s['black_accuracy']}")
        lines.append(f"- Performance: White {s['white_performance']} / Black {s['black_performance']}")
        lines.append(f"- Opening: {s['opening']}")
        if g["classification_mismatches"]:
            lines.append("\n### Classification discrepancies\n")
            lines.append("| Ply | SAN | Chess.com ref | Local | EP loss | Explanation |")
            lines.append("| ---: | --- | --- | --- | ---: | --- |")
            for m in g["classification_mismatches"]:
                lines.append(f"| {m['ply']} | {m['san']} | {m['expected']} | {m['actual']} | "
                             f"{m['ep_loss']} | {m['explanation']} |")
        else:
            lines.append("\nAll referenced move classifications matched.")
        for color in ("white", "black"):
            a = g["accuracy"].get(color)
            if a:
                status = "OK" if a["within_tolerance"] else "DIFF"
                lines.append(f"\n- {color.title()} accuracy: ref {a['reference']} vs local {a['actual']} "
                             f"(diff {a['diff']:+.1f}, tolerance ±{a['tolerance']}) [{status}]")
                if a.get("explanation"):
                    lines.append(f"  - {a['explanation']}")
            p = g["performance"].get(color)
            if p:
                status = "OK" if p["within_tolerance"] else "DIFF"
                lines.append(f"\n- {color.title()} performance: ref {p['reference']} vs local {p['actual']} "
                             f"(diff {p['diff']:+d}, tolerance ±{p['tolerance']}) [{status}]")
                if p.get("explanation"):
                    lines.append(f"  - {p['explanation']}")
        km = g["key_moments"]
        lines.append(f"\n- Key moments: expected {km['expected']}, local {km['actual']}, "
                     f"missing {km['missing']}, extra {km['extra']}")
        if km.get("explanation"):
            lines.append(f"  - {km['explanation']}")
        lines.append("")

    lines.append("## Why discrepancies occur\n")
    lines.append("- **Undocumented Chess.com algorithms**: the per-rating Expected Points curve, "
                 "CAPS2 accuracy formula, performance-rating mapping, and exact Brilliant/Great/"
                 "Tricky/Miss rules are not published.")
    lines.append("- **Engine version**: Chess.com uses its own Stockfish build/settings; local "
                 "Stockfish version may rank near-equal moves differently.")
    lines.append("- **Evaluation depth**: shallow/deep searches disagree on tactical positions and "
                 "top-move ties; change `--depth` to test sensitivity.")
    lines.append("- **Player-rating adjustments**: expected points, winning/losing thresholds, "
                 "sacrifice generosity, and performance expectations depend on the player's rating; "
                 "reference PGNs use explicit WhiteElo/BlackElo headers.")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--depth", type=int, default=int(os.environ.get("BENCH_DEPTH", "10")))
    parser.add_argument("--multipv", type=int, default=int(os.environ.get("BENCH_MULTIPV", "3")))
    parser.add_argument("--threads", type=int, default=1)
    parser.add_argument("--out", default=os.path.join(BENCH_DIR, "report.json"))
    parser.add_argument("--md", default=os.path.join(BENCH_DIR, "report.md"))
    args = parser.parse_args()

    report = await run_benchmarks(args.depth, args.multipv, args.threads)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)
    write_markdown(report, args.md)
    t = report["totals"]
    print(f"Benchmark complete: {t['classification_matches']}/{t['moves_compared']} classifications matched; "
          f"accuracy within tol {t['accuracy_within_tolerance']}/{t['accuracy_checks']}; "
          f"performance within tol {t['performance_within_tolerance']}/{t['performance_checks']}; "
          f"key moments {t['key_moment_matches']}/{t['key_moment_checks']}")
    print(f"Wrote {args.out} and {args.md}")


if __name__ == "__main__":
    asyncio.run(main())
