"""Chess.com-style Game Review model.

Implements the publicly documented Classification V2 (Expected Points) model,
a CAPS2-inspired accuracy score (expected-points loss based, *not* ACPL),
and a rating-anchored performance rating.

Chess.com does not publish the exact per-rating Expected Points curve, the
CAPS2 formula, or the exact special-move rules.  Every approximation is kept
in one place, is deterministic, and can be configured / calibrated here.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field, asdict
from typing import Optional

import chess


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------
@dataclass
class ReviewConfig:
    # Engine
    stockfish_path: str = "/usr/games/stockfish"
    depth: int = 14
    multipv: int = 3
    threads: int = 1          # 1 thread => deterministic Stockfish search
    hash_mb: int = 64
    time_limit: float = 0.0   # optional seconds per position (0 = use depth)

    # Player assumptions
    default_rating: int = 1500
    book_plies: int = 20
    opening_min_plies: int = 12

    # Expected Points curve anchors: (rating, logistic k).
    # Lower rated players convert/defend less reliably, so the same cp swing
    # changes their winning chances less => smaller k.
    ep_k_anchors: tuple = (
        (400, 0.00200),
        (800, 0.00250),
        (1200, 0.00295),
        (1500, 0.00325),
        (1800, 0.00350),
        (2000, 0.00368),
        (2400, 0.00395),
        (2800, 0.00420),
    )

    # Classification V2 expected-points-loss cutoffs (published by Chess.com)
    excellent_max: float = 0.02
    good_max: float = 0.05
    inaccuracy_max: float = 0.10
    mistake_max: float = 0.20

    # CAPS2 approximation: geometric mean of per-move exp(-K * EP loss).
    # K=6 puts typical 1000-1500 games around the published CAPS2 peak (~83)
    # and matches live Chess.com accuracy reference games closely.
    caps2_k: float = 6.0
    caps2_max_move_loss: float = 0.50  # winsorize repeated catastrophes

    # Performance rating: own_rating + slope * (accuracy - expected_accuracy)
    # Calibrated to Chess.com's two documented Help Center examples:
    #   2391 / 75.7% -> 2200, 2404 / 88.4% -> 2650
    performance_slope: float = 34.4
    expected_accuracy_anchors: tuple = (
        (400, 72.5),
        (800, 75.5),
        (1200, 78.0),
        (1600, 79.5),
        (2000, 80.5),
        (2400, 81.25),
        (2800, 81.8),
    )

    # Special move thresholds (approximations of undocumented rules)
    brilliant_max_ep_loss: float = 0.02
    great_max_ep_loss: float = 0.02
    miss_min_ep_loss: float = 0.05
    # Tricky is disabled by default: its heuristic is not reliable enough.
    enable_tricky: bool = False

    def to_dict(self) -> dict:
        return asdict(self)


DEFAULT_CONFIG = ReviewConfig()

# Piece values used by sacrifice / threat detection
PIECE_VALUES = {
    chess.PAWN: 1.0,
    chess.KNIGHT: 3.0,
    chess.BISHOP: 3.0,
    chess.ROOK: 5.0,
    chess.QUEEN: 9.0,
    chess.KING: 100.0,
}


# ---------------------------------------------------------------------------
# Interpolation helpers
# ---------------------------------------------------------------------------
def _interp(anchors, x: float) -> float:
    if x <= anchors[0][0]:
        return anchors[0][1]
    if x >= anchors[-1][0]:
        return anchors[-1][1]
    for (x0, y0), (x1, y1) in zip(anchors, anchors[1:]):
        if x0 <= x <= x1:
            t = (x - x0) / (x1 - x0)
            return y0 + t * (y1 - y0)
    return anchors[-1][1]


def ep_k_for_rating(rating: float, config: ReviewConfig = DEFAULT_CONFIG) -> float:
    return _interp(config.ep_k_anchors, float(rating))


def expected_accuracy_for_rating(rating: float, config: ReviewConfig = DEFAULT_CONFIG) -> float:
    return _interp(config.expected_accuracy_anchors, float(rating))


# ---------------------------------------------------------------------------
# Expected Points
# ---------------------------------------------------------------------------
def score_to_white_dict(score) -> dict:
    """Convert a python-chess PovScore to a serialisable white-POV dict."""
    w = score.white()
    mate = w.mate()
    if mate is not None:
        return {"cp": None, "mate": int(mate)}
    cp = w.score()
    return {"cp": int(cp if cp is not None else 0), "mate": None}


def white_eval_cp(ev: dict, mate_score: int = 10000) -> int:
    if ev is None:
        return 0
    if ev.get("mate") is not None:
        m = int(ev["mate"])
        # Mate in N for white => large positive; being mated => large negative
        return int(math.copysign(mate_score, m)) if m else mate_score
    cp = ev.get("cp")
    return int(cp if cp is not None else 0)


def expected_points(ev: dict, mover_color: bool, rating: float,
                    config: ReviewConfig = DEFAULT_CONFIG) -> float:
    """Expected points (0..1) for `mover_color` from a white-POV evaluation."""
    if ev is None:
        return 0.5
    mate = ev.get("mate")
    if mate is not None:
        mate = int(mate)
        if mate > 0:
            return 1.0 if mover_color == chess.WHITE else 0.0
        if mate < 0:
            return 1.0 if mover_color == chess.BLACK else 0.0
    cp_white = ev.get("cp") or 0
    cp = float(cp_white) if mover_color == chess.WHITE else -float(cp_white)
    cp = max(-3000.0, min(3000.0, cp))
    k = ep_k_for_rating(rating, config)
    try:
        return 1.0 / (1.0 + math.exp(-k * cp))
    except OverflowError:
        return 1.0 if cp > 0 else 0.0


def rating_thresholds(rating: float, config: ReviewConfig = DEFAULT_CONFIG) -> dict:
    """Rating-adjusted winning/losing thresholds used by Great/Miss rules.

    Higher-rated players can convert a smaller advantage, so their EP
    threshold for "winning" is slightly lower.  (Expected Points itself is
    also rating-conditioned, so the adjustment is deliberately modest.)
    """
    win = 0.78 - (float(rating) - 800.0) * 0.00004
    win = max(0.70, min(0.80, win))
    lose = 1.0 - win
    return {"win": win, "lose": lose}


# ---------------------------------------------------------------------------
# Material / SEE / sacrifice / threat detection
# ---------------------------------------------------------------------------
def material_value(board: chess.Board, color: bool) -> float:
    total = 0.0
    for sq, piece in board.piece_map().items():
        if piece.color == color:
            total += PIECE_VALUES[piece.piece_type]
    return total


def material_balance(board: chess.Board, color: bool) -> float:
    return material_value(board, color) - material_value(board, not color)


def _see_capture_gain(board: chess.Board, sq: int, side_to_move: bool, depth: int = 0) -> float:
    """Best net material gain for `side_to_move` capturing on `sq` (simple SEE)."""
    if depth > 12:
        return 0.0
    target = board.piece_at(sq)
    if target is None or target.color == side_to_move:
        return 0.0
    legal = list(board.generate_legal_moves(to_mask=chess.BB_SQUARES[sq]))
    if not legal:
        return 0.0
    # choose least valuable attacker (stable tie-break by square)
    best_move = None
    best_val = None
    for mv in legal:
        attacker = board.piece_at(mv.from_square)
        val = PIECE_VALUES[attacker.piece_type]
        if best_val is None or val < best_val or (val == best_val and mv.from_square < best_move.from_square):
            best_val = val
            best_move = mv
    captured_val = PIECE_VALUES[target.piece_type]
    b = board.copy(stack=False)
    b.push(best_move)
    opp_gain = _see_capture_gain(b, sq, not side_to_move, depth + 1)
    return max(0.0, captured_val - opp_gain)


def hanging_loss(board: chess.Board, color: bool, max_pieces: int = 6) -> float:
    """Approximate material the opponent can win by capturing `color` pieces."""
    opp = not color
    losses = []
    for sq, piece in board.piece_map().items():
        if piece.color != color or piece.piece_type == chess.KING:
            continue
        if board.is_attacked_by(opp, sq):
            gain = _see_capture_gain(board, sq, opp)
            if gain > 0:
                losses.append(gain)
    losses.sort(reverse=True)
    return sum(losses[:max_pieces])


def sacrifice_threshold(rating: float) -> float:
    # Net material investment required.  A minor piece for a pawn (net 2) or
    # an exchange sacrifice (net 2) counts as a piece sacrifice.  Lower-rated
    # players get a more generous threshold (pawn sacrifices can qualify).
    r = float(rating)
    if r >= 1800:
        return 2.0
    if r >= 1000:
        return 1.5
    return 1.0


def is_sacrifice(board_before: chess.Board, move: chess.Move,
                 board_after: chess.Board, mover_color: bool,
                 rating: float, last_move: Optional[chess.Move] = None,
                 last_move_was_capture: Optional[bool] = None) -> bool:
    """Detect a piece sacrifice (material investment / offered piece)."""
    threshold = sacrifice_threshold(rating)

    # Simple recaptures are never sacrifices.
    if is_simple_recapture(board_before, move, last_move, last_move_was_capture):
        return False

    opp = not mover_color
    delta = material_balance(board_after, mover_color) - material_balance(board_before, mover_color)

    # Net material after the opponent's best immediate capture of the moved
    # piece.  An equal exchange (e.g. Bxf3 followed by Qxf3) nets zero and is
    # not a sacrifice.
    moved_piece = board_after.piece_at(move.to_square)
    moved_piece_before = board_before.piece_at(move.from_square)
    moved_capture_gain = 0.0
    if moved_piece is not None and moved_piece.color == mover_color:
        if board_after.is_attacked_by(opp, move.to_square):
            gain = _see_capture_gain(board_after, move.to_square, opp)
            before_gain = 0.0
            if board_before.is_attacked_by(opp, move.from_square):
                before_gain = _see_capture_gain(board_before, move.from_square, opp)
            moved_capture_gain = max(0.0, gain - before_gain)

    net_delta = delta - moved_capture_gain
    moved_value = PIECE_VALUES[moved_piece_before.piece_type] if moved_piece_before else 0.0
    captured_piece = board_before.piece_at(move.to_square)
    captured_value = PIECE_VALUES[captured_piece.piece_type] if captured_piece else 0.0

    # Giving up a higher-value piece for a lower-value capture while the moved
    # piece can be recaptured is treated as a sacrifice (e.g. rook takes knight
    # in an exchange-sacrifice combination), even if a deeper SEE sequence
    # eventually recoups equal material.
    if (board_before.is_capture(move)
            and moved_value >= captured_value + 2.0
            and board_after.is_attacked_by(opp, move.to_square)
            and moved_capture_gain > 0):
        return True

    if float(rating) >= 1200:
        # A piece sacrifice (minor piece or more) that loses at least one net
        # point (e.g. knight for two pawns), or any net loss of >= 2 points.
        if moved_value >= 3.0 and net_delta <= -1.0:
            return True
        if net_delta <= -2.0:
            return True
    else:
        # More generous for newer players: even a pawn sacrifice qualifies.
        if net_delta <= -1.0:
            return True

    # Discovered sacrifice / new hanging piece elsewhere (excluding the moved
    # piece already accounted for above).
    before_hang = hanging_loss(board_before, mover_color)
    after_hang = hanging_loss(board_after, mover_color)
    if moved_capture_gain > 0:
        after_hang = max(0.0, after_hang - moved_capture_gain)
    if (after_hang - before_hang) + delta <= -1.0:
        return True
    return False


def fork_threat(board_after: chess.Board, move: chess.Move,
                mover_color: bool, rating: float) -> bool:
    """True if the moved piece forks enough enemy material."""
    moved = board_after.piece_at(move.to_square)
    if moved is None or moved.color != mover_color:
        return False
    opp = not mover_color
    # A forker that can simply be captured for profit is not a real fork threat.
    if _see_capture_gain(board_after, move.to_square, opp) > 0:
        return False
    targets = []
    for sq in board_after.attacks(move.to_square):
        p = board_after.piece_at(sq)
        if p is not None and p.color == opp:
            targets.append((sq, p))
    if len(targets) < 2:
        return False
    # Rating-adjusted severity: higher rated players need a more meaningful fork
    if rating < 1200:
        min_total = 3.0
    elif rating < 1800:
        min_total = 4.0
    else:
        min_total = 5.0
    total = sum(PIECE_VALUES[p.piece_type] for _, p in targets)
    if total < min_total:
        return False
    # Require at least one non-pawn target, or two pieces of value >= 3
    if any(p.piece_type != chess.PAWN for _, p in targets):
        return True
    return False


def mate_threat(board_after: chess.Board, mover_color: bool) -> bool:
    """True if the mover threatens mate in 1 (after a null move by opponent)."""
    if board_after.is_check():
        return False
    b = board_after.copy(stack=False)
    try:
        b.push(chess.Move.null())
    except Exception:
        return False
    if b.turn != mover_color:
        return False
    for mv in list(b.legal_moves):
        b.push(mv)
        is_mate = b.is_checkmate()
        b.pop()
        if is_mate:
            return True
    return False


def is_retreat(board_before: chess.Board, move: chess.Move) -> bool:
    if board_before.is_capture(move):
        return False
    piece = board_before.piece_at(move.from_square)
    if piece is None:
        return False
    from_rank = chess.square_rank(move.from_square)
    to_rank = chess.square_rank(move.to_square)
    if piece.color == chess.WHITE:
        return to_rank < from_rank
    return to_rank > from_rank


def is_simple_recapture(board_before: chess.Board, move: chess.Move,
                        last_move: Optional[chess.Move],
                        last_move_was_capture: Optional[bool] = None) -> bool:
    if last_move is None:
        return False
    if not board_before.is_capture(move):
        return False
    if move.to_square != last_move.to_square:
        return False
    if last_move_was_capture is False:
        return False
    victim = board_before.piece_at(move.to_square)
    capturer = board_before.piece_at(move.from_square)
    if victim is None or capturer is None:
        return False
    return PIECE_VALUES[capturer.piece_type] <= PIECE_VALUES[victim.piece_type] + 1.0


def detect_threats(board_before: chess.Board, move: chess.Move,
                   board_after: chess.Board, mover_color: bool,
                   rating: float, last_move: Optional[chess.Move] = None,
                   last_move_was_capture: Optional[bool] = None) -> set:
    threats = set()
    if is_sacrifice(board_before, move, board_after, mover_color, rating, last_move, last_move_was_capture):
        threats.add("sacrifice")
    if fork_threat(board_after, move, mover_color, rating):
        threats.add("fork")
    if mate_threat(board_after, mover_color):
        threats.add("mate")
    return threats


# ---------------------------------------------------------------------------
# Classification V2
# ---------------------------------------------------------------------------
def base_classification(is_best: bool, ep_loss: float,
                        config: ReviewConfig = DEFAULT_CONFIG) -> str:
    if is_best or ep_loss <= 1e-9:
        return "Best"
    if ep_loss <= config.excellent_max:
        return "Excellent"
    if ep_loss <= config.good_max:
        return "Good"
    if ep_loss <= config.inaccuracy_max:
        return "Inaccuracy"
    if ep_loss <= config.mistake_max:
        return "Mistake"
    return "Blunder"


def _only_good_move(lines: list, mover_color: bool, rating: float,
                    config: ReviewConfig) -> bool:
    """Whether the top engine move is the only move that keeps the position."""
    if not lines or len(lines) < 2:
        return False
    eps = []
    for ln in lines:
        ev = ln.get("white_eval")
        eps.append(expected_points(ev, mover_color, rating, config))
    top = eps[0]
    second = eps[1] if len(eps) > 1 else 0.0
    threshold = max(0.08, min(0.16, 0.10 + (float(rating) - 1000.0) * 0.00004))
    return (top - second) >= threshold


def classify_move(
    board_before: chess.Board,
    move: chess.Move,
    board_after: chess.Board,
    eval_before: dict,
    eval_after: dict,
    lines_before: list,
    mover_color: bool,
    rating: float,
    ply: int,
    in_book: bool = False,
    last_move: Optional[chess.Move] = None,
    last_move_was_capture: Optional[bool] = None,
    config: ReviewConfig = DEFAULT_CONFIG,
) -> dict:
    """Classify a single move using Chess.com Classification V2 rules.

    Returns a dict with classification, ep values, base label, reasons, tags.
    """
    best_move = None
    if lines_before:
        best_move = lines_before[0].get("move")
    is_best = best_move is not None and move == best_move

    ep_before = expected_points(eval_before, mover_color, rating, config)
    ep_after = expected_points(eval_after, mover_color, rating, config)
    ep_loss = max(0.0, ep_before - ep_after)

    # If the played move is the engine's top move, the move is Best by definition
    if is_best:
        ep_loss = 0.0

    base = base_classification(is_best, ep_loss, config)
    reasons = [f"base:{base}", f"ep_loss:{ep_loss:.4f}"]
    tags = []

    # Delivering checkmate is always simply the Best move on Chess.com.
    if board_after.is_checkmate():
        return {
            "classification": "Best",
            "base_classification": "Best",
            "ep_before": round(ep_before, 6),
            "ep_after": round(ep_before, 6),
            "ep_loss": 0.0,
            "is_best": bool(is_best),
            "rank": 1 if is_best else 0,
            "tags": [],
            "reasons": reasons + ["checkmate:best"],
        }

    # --- Special rules -----------------------------------------------------
    # Brilliant: best/nearly-best + piece sacrifice, not in a bad position
    # afterwards, and not completely winning even before the move.
    nearly_best = is_best or ep_loss <= config.brilliant_max_ep_loss
    if not nearly_best and lines_before:
        # allow rank 2 if essentially equal
        if len(lines_before) > 1:
            top_ep = expected_points(lines_before[0]["white_eval"], mover_color, rating, config)
            for ln in lines_before[1:2]:
                if ln.get("move") == move:
                    ep_move = expected_points(ln["white_eval"], mover_color, rating, config)
                    if top_ep - ep_move <= config.brilliant_max_ep_loss:
                        nearly_best = True

    win_th = rating_thresholds(rating, config)["win"]
    brilliant = False
    if nearly_best and not in_book:
        sac = is_sacrifice(board_before, move, board_after, mover_color, rating,
                           last_move, last_move_was_capture)
        if sac:
            tags.append("sacrifice")
            # Must not be in a bad position after, and not already completely
            # winning before the move (so it is a real sacrifice, not a flourish)
            if ep_after >= 0.50 and ep_before <= max(0.95, win_th + 0.10):
                brilliant = True
                reasons.append("brilliant:sacrifice")

    # Great: best/nearly best + (only good move OR changes game outcome)
    great = False
    if not brilliant and nearly_best:
        lose_th = rating_thresholds(rating, config)["lose"]
        legal_count = board_before.legal_moves.count()
        forced_or_recapture = (
            legal_count <= 1
            or is_simple_recapture(board_before, move, last_move, last_move_was_capture)
        )
        if (not forced_or_recapture
                and is_best and ep_before > lose_th and ep_before < win_th
                and ep_after > lose_th
                and _only_good_move(lines_before, mover_color, rating, config)):
            great = True
            reasons.append("great:only_good_move")
        elif not forced_or_recapture:
            turning = False
            if ep_before < win_th and ep_after >= win_th:
                turning = True
                reasons.append("great:equal_to_winning")
            elif ep_before <= lose_th and ep_after >= 0.45:
                turning = True
                reasons.append("great:losing_to_equal")
            elif ep_before <= lose_th and ep_after >= win_th:
                turning = True
                reasons.append("great:losing_to_winning")
            if turning and (ep_after - ep_before) >= 0.10:
                great = True

    # Tricky: Good or Inaccuracy that creates a difficult, unique threat
    # (disabled by default until the heuristic is reliable)
    tricky = False
    if (config.enable_tricky and not brilliant and not great
            and base in ("Good", "Inaccuracy") and not in_book):
        if not is_retreat(board_before, move) and not is_simple_recapture(board_before, move, last_move, last_move_was_capture):
            played_threats = detect_threats(board_before, move, board_after,
                                            mover_color, rating, last_move, last_move_was_capture)
            if played_threats:
                best_threats = set()
                if best_move is not None and best_move != move and best_move in board_before.pseudo_legal_moves:
                    b_best = board_before.copy(stack=False)
                    b_best.push(best_move)
                    best_threats = detect_threats(board_before, best_move, b_best,
                                                  mover_color, rating, last_move, last_move_was_capture)
                unique = played_threats - best_threats
                if unique:
                    tricky = True
                    tags.extend(sorted(played_threats))
                    reasons.append("tricky:unique_threat:" + ",".join(sorted(unique)))

    # Book: conventional opening move from the opening book
    book = False
    if in_book and not brilliant and not great and not tricky and base in ("Best", "Excellent", "Good"):
        book = True
        reasons.append("book:opening_theory")

    # Miss: had a winning position, missed the win (ends equal/worse)
    miss = False
    if (not brilliant and not great and not tricky and not book
            and base in ("Inaccuracy", "Mistake", "Blunder")
            and ep_before >= win_th and ep_after < win_th
            and ep_loss >= config.miss_min_ep_loss):
        miss = True
        reasons.append("miss:failed_to_capitalize_win")

    if brilliant:
        label = "Brilliant"
    elif great:
        label = "Great"
    elif tricky:
        label = "Tricky"
    elif book:
        label = "Book"
    elif miss:
        label = "Miss"
    else:
        label = base

    # rank among multipv lines (1-based, 0 if not found)
    rank = 0
    for i, ln in enumerate(lines_before or []):
        if ln.get("move") == move:
            rank = i + 1
            break

    return {
        "classification": label,
        "base_classification": base,
        "ep_before": round(ep_before, 6),
        "ep_after": round(ep_after, 6),
        "ep_loss": round(ep_loss, 6),
        "is_best": bool(is_best),
        "rank": rank,
        "tags": sorted(set(tags)),
        "reasons": reasons,
    }


# ---------------------------------------------------------------------------
# Accuracy (CAPS2-inspired, expected-points-loss based)
# ---------------------------------------------------------------------------
def move_accuracy_from_ep_loss(ep_loss: float,
                               config: ReviewConfig = DEFAULT_CONFIG) -> float:
    """Per-move CAPS2-inspired grade (0..100) from expected-points loss."""
    loss = max(0.0, min(config.caps2_max_move_loss, float(ep_loss)))
    return 100.0 * math.exp(-config.caps2_k * loss)


def game_accuracy(ep_losses: list, config: ReviewConfig = DEFAULT_CONFIG) -> float:
    """Aggregate accuracy: geometric mean of per-move grades.

    This equals 100 * exp(-K * mean(winsorized EP loss)) and deliberately does
    not use average centipawn loss (ACPL).  Perfect games score 100.
    """
    if not ep_losses:
        return 100.0
    losses = [max(0.0, min(config.caps2_max_move_loss, float(x))) for x in ep_losses]
    mean_loss = sum(losses) / len(losses)
    return round(100.0 * math.exp(-config.caps2_k * mean_loss), 1)


def performance_rating(accuracy: float, own_rating: float,
                       config: ReviewConfig = DEFAULT_CONFIG) -> int:
    """Rating-anchored Game Rating (performance rating).

    Compares the player's accuracy with what is expected at their rating.
    Averaged over games this is anchored to the player's actual rating, and it
    reproduces the documented direction (above/below own rating) and the
    public Help Center examples within a small tolerance.
    """
    expected = expected_accuracy_for_rating(own_rating, config)
    perf = float(own_rating) + config.performance_slope * (float(accuracy) - expected)
    return int(round(max(100.0, min(3500.0, perf))))


# ---------------------------------------------------------------------------
# Game phases
# ---------------------------------------------------------------------------
def is_endgame_position(board: chess.Board) -> bool:
    queens = 0
    non_pawn_material = 0.0
    pieces = 0
    for piece in board.piece_map().values():
        if piece.piece_type == chess.KING:
            continue
        if piece.piece_type == chess.QUEEN:
            queens += 1
        if piece.piece_type != chess.PAWN:
            non_pawn_material += PIECE_VALUES[piece.piece_type]
            pieces += 1
    if non_pawn_material <= 13.0:
        return True
    if queens == 0 and non_pawn_material <= 24.0:
        return True
    if queens == 0 and pieces <= 6:
        return True
    return False


def assign_phases(boards_before: list, book_plies: list,
                  config: ReviewConfig = DEFAULT_CONFIG) -> list:
    """Assign opening / middlegame / endgame to each ply deterministically."""
    n = len(boards_before)
    last_book = max(book_plies) if book_plies else 0
    opening_end = min(28, max(config.opening_min_plies, last_book + 1))
    phases = []
    endgame_started = False
    for i, board in enumerate(boards_before):
        if is_endgame_position(board):
            endgame_started = True
        if endgame_started:
            phases.append("endgame")
        elif i < opening_end:
            phases.append("opening")
        else:
            phases.append("middlegame")
    return phases


def phase_grade(accuracy: float) -> str:
    """Convert a phase accuracy to a classification glyph (Report Card style)."""
    if accuracy >= 97:
        return "Brilliant"
    if accuracy >= 93:
        return "Great"
    if accuracy >= 88:
        return "Best"
    if accuracy >= 82:
        return "Excellent"
    if accuracy >= 74:
        return "Good"
    if accuracy >= 64:
        return "Inaccuracy"
    if accuracy >= 52:
        return "Mistake"
    return "Blunder"
