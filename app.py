import asyncio
import io
import json
import math
import os
import re
import time
from dataclasses import replace

import chess
import chess.engine
import chess.pgn
from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from review_engine import (
    DEFAULT_CONFIG,
    ReviewConfig,
    assign_phases,
    classify_move,
    expected_points,
    game_accuracy,
    move_accuracy_from_ep_loss,
    performance_rating,
    phase_grade,
    score_to_white_dict,
    white_eval_cp,
)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
THEME_DIR = os.path.join(BASE_DIR, "chess.com", "theme")
ASSETS_DIR = os.path.join(BASE_DIR, "assets")

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)
if os.path.isdir(THEME_DIR):
    app.mount("/theme", StaticFiles(directory=THEME_DIR), name="theme")
if os.path.isdir(ASSETS_DIR):
    app.mount("/assets", StaticFiles(directory=ASSETS_DIR), name="assets")


# --- Configuration (env-configurable, per-request overridable) -------------
def build_config(**overrides) -> ReviewConfig:
    cfg = ReviewConfig(
        stockfish_path=os.environ.get("STOCKFISH_PATH", "/usr/games/stockfish"),
        depth=int(os.environ.get("ANALYSIS_DEPTH", "14")),
        multipv=int(os.environ.get("ANALYSIS_MULTIPV", "3")),
        threads=int(os.environ.get("ANALYSIS_THREADS", "1")),
        hash_mb=int(os.environ.get("ANALYSIS_HASH", "64")),
        time_limit=float(os.environ.get("ANALYSIS_TIME", "0") or 0),
        default_rating=int(os.environ.get("DEFAULT_RATING", "1500")),
        book_plies=int(os.environ.get("BOOK_PLIES", "20")),
        caps2_k=float(os.environ.get("CAPS2_K", "6.0")),
    )
    valid = set(ReviewConfig.__dataclass_fields__.keys())
    clean = {k: v for k, v in overrides.items() if v is not None and k in valid}
    if clean:
        cfg = replace(cfg, **clean)
    return cfg


CONFIG = build_config()

analysis_results = {}
cancelled_games = set()
engine_info_cache = {}
MAX_STORED_RESULTS = 25


class AnalysisCancelled(Exception):
    pass


def prune_analysis_results():
    """Drop old finished results so long-running servers do not leak memory."""
    if len(analysis_results) <= MAX_STORED_RESULTS:
        return
    for gid in list(analysis_results.keys()):
        if len(analysis_results) <= MAX_STORED_RESULTS:
            break
        if analysis_results[gid].get("status") not in ("processing", "queued"):
            analysis_results.pop(gid, None)

# Opening book: normalized FEN -> {"eco": ..., "name": ...}
ECO_BOOK = {}


def normalize_book_fen(fen: str) -> str:
    """Ignore move counters and the en-passant target for opening lookup."""
    parts = fen.split()
    if len(parts) < 4:
        return fen
    return " ".join((parts[0], parts[1], parts[2], "-"))


def load_eco_book():
    global ECO_BOOK
    try:
        path = os.path.join(ASSETS_DIR, "opening.json")
        if not os.path.isfile(path):
            path = os.path.join(BASE_DIR, "opening.json")
        with open(path, "r", encoding="utf-8") as f:
            raw = json.load(f)
        ECO_BOOK = {normalize_book_fen(k): v for k, v in raw.items()}
        print(f"Loaded {len(ECO_BOOK)} opening positions from opening.json.")
    except Exception as e:
        print(f"Could not load opening book: {e}")
        ECO_BOOK = {}


load_eco_book()


class PgnRequest(BaseModel):
    pgn: str
    depth: int | None = None
    multipv: int | None = None
    threads: int | None = None
    hash_mb: int | None = None
    time_limit: float | None = None
    white_rating: int | None = None
    black_rating: int | None = None
    rating: int | None = None


def parse_rating(value, fallback: int) -> int:
    if value is None:
        return fallback
    m = re.search(r"\d+", str(value))
    if not m:
        return fallback
    r = int(m.group(0))
    if r <= 0:
        return fallback
    return max(100, min(3500, r))


def opening_from_book(fen: str):
    val = ECO_BOOK.get(normalize_book_fen(fen))
    if isinstance(val, str):
        return {"name": val, "eco": None}
    if isinstance(val, dict):
        return {"name": val.get("name", "Standard Game"), "eco": val.get("eco")}
    return None


def get_opening_info(game):
    best = {"name": "Standard Game", "eco": None}
    board = game.board()
    for move in game.mainline_moves():
        board.push(move)
        info = opening_from_book(board.fen())
        if info:
            best = info
    return best


def format_suggested_line(board: chess.Board, pv_line: list) -> str:
    temp_board = board.copy()
    line_moves = []
    for i, pv_move in enumerate(pv_line[:8]):
        if pv_move not in temp_board.legal_moves:
            break
        move_num = temp_board.fullmove_number
        is_white_turn = temp_board.turn == chess.WHITE
        san_str = temp_board.san(pv_move)
        if is_white_turn:
            line_moves.append(f"{move_num}. {san_str}")
        else:
            if i == 0:
                line_moves.append(f"{move_num}... {san_str}")
            else:
                line_moves.append(san_str)
        temp_board.push(pv_move)
    return " ".join(line_moves)


def format_eval(ev: dict):
    if ev is None:
        return 0.0
    if ev.get("mate") is not None:
        m = int(ev["mate"])
        return f"{'-' if m < 0 else ''}M{abs(m)}"
    cp = ev.get("cp") or 0
    return round(cp / 100.0, 2)


def _mover_score_key(ev: dict, mover_color: bool) -> float:
    """Sort key for engine lines from the mover's point of view."""
    if ev is None:
        return 0.0
    if ev.get("mate") is not None:
        m = int(ev["mate"])
        positive_for_white = m > 0
        good_for_mover = positive_for_white if mover_color == chess.WHITE else not positive_for_white
        val = 100000.0 - abs(m) * 10.0
        return val if good_for_mover else -val
    cp = float(ev.get("cp") or 0)
    return cp if mover_color == chess.WHITE else -cp


async def run_analysis(game_id: str, pgn_text: str, overrides: dict | None = None):
    overrides = overrides or {}
    cfg = build_config(**overrides)
    started_at = time.time()
    analysis_results[game_id] = {
        "status": "processing",
        "progress": {
            "completed": 0,
            "total": 0,
            "percent": 0,
            "phase": "Parsing PGN",
            "current_san": None,
            "elapsed": 0,
        },
        "moves": [],
        "summary": {},
    }
    if game_id in cancelled_games:
        analysis_results[game_id] = {
            "status": "cancelled",
            "error": "Analysis cancelled",
            "progress": {"completed": 0, "total": 0, "percent": 0, "phase": "Cancelled", "current_san": None, "elapsed": 0},
            "moves": [],
            "summary": {},
        }
        cancelled_games.discard(game_id)
        return

    pgn_io = io.StringIO(pgn_text)
    game = chess.pgn.read_game(pgn_io)
    if not game:
        analysis_results[game_id] = {"status": "failed", "error": "Invalid PGN"}
        return

    default_rating = overrides.get("rating") or cfg.default_rating
    white_rating = parse_rating(
        overrides.get("white_rating") or game.headers.get("WhiteElo"), default_rating
    )
    black_rating = parse_rating(
        overrides.get("black_rating") or game.headers.get("BlackElo"), default_rating
    )
    player_ratings = {chess.WHITE: white_rating, chess.BLACK: black_rating}

    opening_info = get_opening_info(game)
    moves_to_analyze = list(game.mainline())
    if not moves_to_analyze:
        analysis_results[game_id] = {"status": "failed", "error": "PGN contains no moves"}
        return

    total_moves = len(moves_to_analyze)

    def check_cancelled():
        if game_id in cancelled_games:
            raise AnalysisCancelled()

    def update_progress(completed: int, phase: str, current_san=None):
        result = analysis_results.get(game_id)
        if result is None:
            return
        total = total_moves
        pct = round((completed / total) * 100, 1) if total else 0
        result["status"] = "processing"
        result["progress"] = {
            "completed": completed,
            "total": total,
            "percent": pct,
            "phase": phase,
            "current_san": current_san,
            "elapsed": round(time.time() - started_at, 1),
        }

    update_progress(0, "Starting engine")

    # Build the board timeline once: positions[0] = initial, positions[i+1] = after ply i
    boards_before = []
    boards_after = []
    board = game.board()
    for node in moves_to_analyze:
        boards_before.append(board.copy(stack=False))
        board.push(node.move)
        boards_after.append(board.copy(stack=False))
    positions = [game.board()] + boards_after

    # Time control parsing
    base_time = None
    increment = 0
    tc = game.headers.get("TimeControl", "")
    if "+" in tc:
        try:
            base_time = int(tc.split("+")[0])
            increment = int(tc.split("+")[1])
        except ValueError:
            pass
    elif tc.isdigit():
        base_time = int(tc)
    last_clock = {chess.WHITE: base_time, chess.BLACK: base_time}

    try:
        transport, engine = await chess.engine.popen_uci(cfg.stockfish_path)
        await engine.configure({"Threads": cfg.threads, "Hash": cfg.hash_mb})
    except Exception as e:
        analysis_results[game_id] = {"status": "failed", "error": f"Stockfish error: {str(e)}"}
        return

    engine_name = "Stockfish"
    try:
        eng_id = engine.id() if callable(engine.id) else engine.id
        if isinstance(eng_id, dict):
            engine_name = eng_id.get("name", engine_name)
        elif isinstance(eng_id, str):
            engine_name = eng_id
    except Exception:
        pass

    try:
        if cfg.time_limit and cfg.time_limit > 0:
            limit = chess.engine.Limit(time=cfg.time_limit)
        else:
            limit = chess.engine.Limit(depth=cfg.depth)

        cache = {}

        async def analyze_position(pos: chess.Board):
            fen = pos.fen()
            if fen in cache:
                return cache[fen]
            if pos.is_checkmate():
                # Side to move is checkmated.
                white_eval = {"cp": None, "mate": -1 if pos.turn == chess.WHITE else 1}
                result = {
                    "lines": [],
                    "best_move": None,
                    "white_eval": white_eval,
                    "suggested_line": "",
                }
                cache[fen] = result
                return result
            if pos.is_stalemate() or pos.is_insufficient_material() or pos.can_claim_draw():
                result = {
                    "lines": [],
                    "best_move": None,
                    "white_eval": {"cp": 0, "mate": None},
                    "suggested_line": "",
                }
                cache[fen] = result
                return result
            # Clear the transposition table so each position is evaluated
            # independently and deterministically (no history/order effects).
            try:
                await engine.configure({"Clear Hash": None})
            except Exception:
                pass
            info = await engine.analyse(pos, limit, multipv=cfg.multipv)
            infos = [info] if isinstance(info, dict) else list(info)
            lines = []
            for d in infos:
                pv = list(d.get("pv") or [])
                if not pv:
                    continue
                lines.append({
                    "move": pv[0],
                    "pv": pv,
                    "white_eval": score_to_white_dict(d["score"]),
                })
            mover_color = pos.turn
            lines.sort(key=lambda ln: (
                -_mover_score_key(ln["white_eval"], mover_color),
                ln["move"].uci(),
            ))
            result = {
                "lines": lines,
                "best_move": lines[0]["move"] if lines else None,
                "white_eval": lines[0]["white_eval"] if lines else {"cp": 0, "mate": None},
                "suggested_line": format_suggested_line(pos, lines[0]["pv"] if lines else []),
            }
            cache[fen] = result
            return result

        check_cancelled()
        pos_results = []
        for pos_idx, pos in enumerate(positions):
            check_cancelled()
            pos_results.append(await analyze_position(pos))
            completed = min(pos_idx, total_moves)
            current_idx = min(max(pos_idx - 1, 0), total_moves - 1)
            current_san = moves_to_analyze[current_idx].san() if total_moves else None
            update_progress(completed, "Analyzing", current_san)
        check_cancelled()
        update_progress(total_moves, "Classifying moves")

        book_plies = []
        for i, node in enumerate(moves_to_analyze):
            if i < cfg.book_plies and opening_from_book(boards_after[i].fen()):
                book_plies.append(i)
        phases = assign_phases(boards_before, book_plies, cfg)

        analyzed_moves = []
        ep_losses = {chess.WHITE: [], chess.BLACK: []}
        phase_losses = {
            chess.WHITE: {"opening": [], "middlegame": [], "endgame": []},
            chess.BLACK: {"opening": [], "middlegame": [], "endgame": []},
        }
        classification_counts = {
            chess.WHITE: {},
            chess.BLACK: {},
        }

        for index, node in enumerate(moves_to_analyze):
            check_cancelled()
            board_before = boards_before[index]
            board_after = boards_after[index]
            turn = board_before.turn
            played_move = node.move
            san_move = node.san()
            rating = player_ratings[turn]

            # Player thinking time
            time_taken = None
            current_clock = node.clock()
            if current_clock is not None:
                if last_clock[turn] is not None:
                    time_taken = last_clock[turn] - current_clock + increment
                    time_taken = max(0.1, time_taken)
                last_clock[turn] = current_clock

            before = pos_results[index]
            after = pos_results[index + 1]
            lines_before = before["lines"]
            eval_before = before["white_eval"]
            eval_after = after["white_eval"]

            # Keep before/after comparison at the same search depth when the
            # played move is one of the pre-move MultiPV lines; otherwise the
            # child position gets one extra ply of search and a best move can
            # look like a small loss.
            eval_after_for_classify = eval_after
            for ln in lines_before:
                if ln["move"] == played_move:
                    eval_after_for_classify = ln["white_eval"]
                    break

            in_book = index in book_plies
            last_move = moves_to_analyze[index - 1].move if index > 0 else None
            last_move_was_capture = None
            if index > 0 and last_move is not None:
                last_move_was_capture = boards_before[index - 1].is_capture(last_move)
            cls = classify_move(
                board_before=board_before,
                move=played_move,
                board_after=board_after,
                eval_before=eval_before,
                eval_after=eval_after_for_classify,
                lines_before=lines_before,
                mover_color=turn,
                rating=rating,
                ply=index + 1,
                in_book=in_book,
                last_move=last_move,
                last_move_was_capture=last_move_was_capture,
                config=cfg,
            )

            ep_loss = cls["ep_loss"]
            # Opening-book moves are theory and are not penalized in accuracy.
            accuracy_ep_loss = 0.0 if cls["classification"] == "Book" else ep_loss
            move_acc = round(move_accuracy_from_ep_loss(accuracy_ep_loss, cfg), 1)
            ep_losses[turn].append(accuracy_ep_loss)
            phase_losses[turn][phases[index]].append(accuracy_ep_loss)
            classification_counts[turn][cls["classification"]] = (
                classification_counts[turn].get(cls["classification"], 0) + 1
            )

            best_move = before["best_move"]
            best_move_san = ""
            if best_move is not None and best_move in board_before.legal_moves:
                best_move_san = board_before.san(best_move)

            analyzed_moves.append({
                "ply": index + 1,
                "san": san_move,
                "turn": "white" if turn == chess.WHITE else "black",
                "from_square": chess.square_name(played_move.from_square),
                "to_square": chess.square_name(played_move.to_square),
                "fen": board_after.fen(),
                "best_move": best_move.uci() if best_move else "",
                "best_move_san": best_move_san,
                "suggested_line": before["suggested_line"],
                "eval": format_eval(eval_after),
                "eval_before": format_eval(eval_before),
                "eval_before_cp": white_eval_cp(eval_before),
                "eval_after_cp": white_eval_cp(eval_after),
                "classification": cls["classification"],
                "classification_reason": cls["reasons"][-1] if cls["reasons"] else "",
                "base_classification": cls["base_classification"],
                "ep_before": cls["ep_before"],
                "ep_after": cls["ep_after"],
                "ep_loss": cls["ep_loss"],
                "move_accuracy": move_acc,
                "rank": cls["rank"],
                "tags": cls["tags"],
                "reasons": cls["reasons"],
                "phase": phases[index],
                "rating_used": rating,
                "is_book": bool(in_book),
                "time_taken": time_taken,
            })

        white_acc = game_accuracy(ep_losses[chess.WHITE], cfg)
        black_acc = game_accuracy(ep_losses[chess.BLACK], cfg)
        white_perf = performance_rating(white_acc, white_rating, cfg)
        black_perf = performance_rating(black_acc, black_rating, cfg)

        def phase_summary(color):
            out = {}
            for phase in ("opening", "middlegame", "endgame"):
                losses = phase_losses[color][phase]
                if losses:
                    acc = game_accuracy(losses, cfg)
                    out[phase] = {"accuracy": acc, "grade": phase_grade(acc), "moves": len(losses)}
                else:
                    out[phase] = {"accuracy": None, "grade": None, "moves": 0}
            return out

        # Key moments: special/error classifications + last book move
        key_classes = {"Brilliant", "Great", "Tricky", "Miss", "Blunder", "Mistake"}
        key_moments = []
        for m in analyzed_moves:
            if m["classification"] in key_classes:
                key_moments.append({
                    "ply": m["ply"],
                    "san": m["san"],
                    "turn": m["turn"],
                    "classification": m["classification"],
                    "ep_loss": m["ep_loss"],
                    "best_move_san": m["best_move_san"],
                    "phase": m["phase"],
                    "reason": m["reasons"][-1] if m["reasons"] else "",
                })
        if book_plies:
            last_book_idx = max(book_plies)
            lm = analyzed_moves[last_book_idx]
            key_moments.append({
                "ply": lm["ply"],
                "san": lm["san"],
                "turn": lm["turn"],
                "classification": lm["classification"],
                "ep_loss": lm["ep_loss"],
                "best_move_san": lm["best_move_san"],
                "phase": lm["phase"],
                "reason": "last_book_move",
            })
        key_moments.sort(key=lambda x: x["ply"])

        analysis_results[game_id] = {
            "status": "completed",
            "progress": {
                "completed": total_moves,
                "total": total_moves,
                "percent": 100,
                "phase": "Completed",
                "current_san": None,
                "elapsed": round(time.time() - started_at, 1),
            },
            "summary": {
                "white_accuracy": white_acc,
                "black_accuracy": black_acc,
                "white_performance": white_perf,
                "black_performance": black_perf,
                "white_rating": white_rating,
                "black_rating": black_rating,
                "white_phase": phase_summary(chess.WHITE),
                "black_phase": phase_summary(chess.BLACK),
                "white_classifications": classification_counts[chess.WHITE],
                "black_classifications": classification_counts[chess.BLACK],
                "opening": opening_info["name"],
                "opening_eco": opening_info["eco"],
                "key_moments": key_moments,
                "last_book_ply": (max(book_plies) + 1) if book_plies else None,
                "engine": {
                    "name": engine_name,
                    "depth": cfg.depth,
                    "multipv": cfg.multipv,
                    "threads": cfg.threads,
                    "hash_mb": cfg.hash_mb,
                    "time_limit": cfg.time_limit,
                },
                "model": {
                    "name": "Chess.com-style Classification V2 + CAPS2 approximation",
                    "expected_points": "rating-conditioned logistic",
                    "accuracy": f"CAPS2-inspired: 100*exp(-{cfg.caps2_k}*mean_EP_loss)",
                    "performance": f"own_rating + {cfg.performance_slope}*(accuracy - expected_accuracy(own_rating))",
                },
            },
            "moves": analyzed_moves,
        }

    except AnalysisCancelled:
        analysis_results[game_id] = {
            "status": "cancelled",
            "error": "Analysis cancelled",
            "progress": {
                "completed": analysis_results.get(game_id, {}).get("progress", {}).get("completed", 0),
                "total": total_moves,
                "percent": analysis_results.get(game_id, {}).get("progress", {}).get("percent", 0),
                "phase": "Cancelled",
                "current_san": None,
                "elapsed": round(time.time() - started_at, 1),
            },
            "moves": [],
            "summary": {},
        }
    except Exception as e:
        analysis_results[game_id] = {"status": "failed", "error": str(e)}
    finally:
        cancelled_games.discard(game_id)
        try:
            await engine.quit()
        except Exception:
            pass


@app.get("/")
async def serve_index():
    return FileResponse(os.path.join(BASE_DIR, "index.html"))


@app.get("/opening.json")
async def serve_opening_book():
    path = os.path.join(ASSETS_DIR, "opening.json")
    if not os.path.isfile(path):
        path = os.path.join(BASE_DIR, "opening.json")
    return FileResponse(path, media_type="application/json")


@app.get("/config")
async def get_config():
    return CONFIG.to_dict()


async def get_engine_info(path: str):
    if path in engine_info_cache:
        return engine_info_cache[path]
    info = {"name": "Unavailable", "path": path, "available": False}
    try:
        transport, engine = await chess.engine.popen_uci(path)
        try:
            eng_id = engine.id() if callable(engine.id) else engine.id
            if isinstance(eng_id, dict):
                info["name"] = eng_id.get("name", "Stockfish")
            elif isinstance(eng_id, str):
                info["name"] = eng_id
            info["available"] = True
        finally:
            await engine.quit()
    except Exception as e:
        info["error"] = str(e)
    engine_info_cache[path] = info
    return info


@app.get("/engine-info")
async def engine_info():
    return await get_engine_info(CONFIG.stockfish_path)


@app.post("/analyze")
async def start_analysis(payload: PgnRequest, background_tasks: BackgroundTasks):
    import uuid
    prune_analysis_results()
    game_id = str(uuid.uuid4())[:8]
    analysis_results[game_id] = {
        "status": "queued",
        "progress": {
            "completed": 0,
            "total": 0,
            "percent": 0,
            "phase": "Queued",
            "current_san": None,
            "elapsed": 0,
        },
        "moves": [],
        "summary": {},
    }
    overrides = {
        "depth": payload.depth,
        "multipv": payload.multipv,
        "threads": payload.threads,
        "hash_mb": payload.hash_mb,
        "time_limit": payload.time_limit,
        "white_rating": payload.white_rating,
        "black_rating": payload.black_rating,
        "rating": payload.rating,
    }
    background_tasks.add_task(run_analysis, game_id, payload.pgn, overrides)
    return {"game_id": game_id, "status": "queued"}


@app.post("/cancel/{game_id}")
async def cancel_analysis(game_id: str):
    if game_id not in analysis_results:
        raise HTTPException(status_code=404, detail="Analysis ID not found")
    status = analysis_results[game_id].get("status")
    if status in ("queued", "processing"):
        cancelled_games.add(game_id)
        return {"game_id": game_id, "status": "cancelling"}
    return {"game_id": game_id, "status": status}


@app.get("/results/{game_id}")
async def get_results(game_id: str):
    if game_id not in analysis_results:
        raise HTTPException(status_code=404, detail="Analysis ID not found")
    return analysis_results[game_id]


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8001")))
