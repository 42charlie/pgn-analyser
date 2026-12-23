import asyncio
import io
import math
import chess
import chess.engine
import chess.pgn
from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel
import json
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

app = FastAPI()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Update to your local path
STOCKFISH_PATH = "/usr/games/stockfish" 
analysis_results = {}

#load the opening book
ECO_BOOK = {}

def load_eco_book():
    global ECO_BOOK
    try:
        # Read directly from your local file!
        with open("opening.json", "r", encoding="utf-8") as f:
            ECO_BOOK = json.load(f)
            print("Loaded Opening Book locally from opening.json.")
    except Exception as e:
        print(f"Could not load local Opening Book: {e}")

# Load it once when the server boots up
load_eco_book()

class PgnRequest(BaseModel):
    pgn: str

def calculate_accuracy(cp_loss: float) -> float:
    return round(100 * math.exp(-0.005 * cp_loss), 1)

def eval_to_win_chance(eval_score, turn):
    """
    Converts a raw engine evaluation score into a winning probability between 0.0 and 1.0.
    Using standard logistic scaling formula (similar to Lichess model).
    """
    # Clamp extreme engine evaluations to avoid math overflows
    eval_score = max(-20.0, min(20.0, eval_score))
    
    # Sigmoid function modeling win percentage
    win_chance = 1 / (1 + 10 ** (-eval_score / 4.0))
    
    # If it is Black's turn to play, invert the percentage perspective
    if turn == chess.BLACK:
        return 1.0 - win_chance
    return win_chance

def classify_move(val_before, val_after, turn, is_only_move=False, is_good_sacrifice=False):
    score_before = val_before / 100.0
    score_after = val_after / 100.0

    prob_before = eval_to_win_chance(score_before, turn)
    prob_after = eval_to_win_chance(score_after, turn)
    prob_drop = prob_before - prob_after

    # Relaxed dynamic drop gates
    if prob_drop >= 0.25:
        return "Blunder"        # Threw away more than 25% equity
    elif prob_drop >= 0.15:
        return "Mistake"        # Threw away 15% - 25% equity
    elif prob_drop >= 0.08:
        return "Inaccuracy"     # Threw away 8% - 15% equity
    elif prob_drop <= 0.015:
        return "Best"           # Wider gate for what is considered an optimal move
    else:
        return "Excellent"      # Perfect safe fallback

def get_opening_name(game):
    best_match = "Standard Game"
    board = game.board()
    # Step through the first 12 moves (24 plies) to find the deepest known opening
    for move in list(game.mainline_moves())[:24]:
        board.push(move)
        fen = board.fen()
        
        # Match the FEN string against the dictionary
        if fen in ECO_BOOK:
            val = ECO_BOOK[fen]
            # Safely extract the name regardless of how the JSON is formatted
            if isinstance(val, str):
                best_match = val
            elif isinstance(val, dict) and "name" in val:
                best_match = val["name"]

    return best_match

async def run_analysis(game_id: str, pgn_text: str):
    analysis_results[game_id] = {"status": "processing", "moves": [], "summary": {}}
    
    pgn_io = io.StringIO(pgn_text)
    game = chess.pgn.read_game(pgn_io)
    if not game:
        analysis_results[game_id] = {"status": "failed", "error": "Invalid PGN"}
        return

    board = game.board()
    opening_name = get_opening_name(game)
    moves_to_analyze = list(game.mainline())
    analyzed_moves = []
    
    # --- ADDED: TIME CONTROL PARSER ---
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

    # Track the running clock for both players
    last_clock = {chess.WHITE: base_time, chess.BLACK: base_time}
    
    try:
        transport, engine = await chess.engine.popen_uci(STOCKFISH_PATH)
        # Give it 2 or 4 threads to make it vastly faster, and 64MB of RAM
        await engine.configure({"Threads": 2, "Hash": 64})
    except Exception as e:
        analysis_results[game_id] = {"status": "failed", "error": f"Stockfish error: {str(e)}"}
        return

    try:
        white_accuracies = []
        black_accuracies = []

        for index, node in enumerate(moves_to_analyze):
            turn = board.turn 
            played_move = node.move
            san_move = node.san()

            # --- CALCULATE REAL PLAYER THINKING TIME ---
            time_taken = None
            current_clock = node.clock()
            
            if current_clock is not None:
                if last_clock[turn] is not None:
                    # Time spent = Old Clock - New Clock + Increment
                    time_taken = last_clock[turn] - current_clock + increment
                    # Prevent negative display if a platform skips increment on move 1
                    time_taken = max(0.1, time_taken) 
                
                # Update the running clock tracker
                last_clock[turn] = current_clock

            # Set a strict depth limit
            depth_limit = chess.engine.Limit(depth=10)

            # 1. Eval before
            info_before = await engine.analyse(board, depth_limit)
            pv_line = info_before.get("pv", [])
            best_move = pv_line[0] if pv_line else None
            val_before = info_before["score"].white().score(mate_score=10000)

            # Generate a 4-move clean sequence string (e.g., "1. e4 e5 2. Nf3 Nc6")
            suggested_line_str = ""
            if pv_line:
                temp_board = board.copy()
                line_moves = []
                # Look at the first 4 moves of the engine's top line
                for i, pv_move in enumerate(pv_line):
                    if pv_move in temp_board.legal_moves:
                        move_num = temp_board.fullmove_number
                        is_white_turn = temp_board.turn == chess.WHITE
                        san_str = temp_board.san(pv_move)
                        
                        if is_white_turn:
                            line_moves.append(f"{move_num}. {san_str}")
                        else:
                            # If the line starts on Black's turn, add "..." spacing
                            if i == 0:
                                line_moves.append(f"{move_num}... {san_str}")
                            else:
                                line_moves.append(san_str)
                                
                        temp_board.push(pv_move)
                    else:
                        break
                suggested_line_str = " ".join(line_moves)

            # 2. Push move and re-analyze
            board.push(played_move)
            info_after = await engine.analyse(board, depth_limit)
            val_after = info_after["score"].white().score(mate_score=10000)

            # 3. Stats
            if turn == chess.WHITE:
                cp_loss = max(0, val_before - val_after)
                white_accuracies.append(calculate_accuracy(cp_loss))
            else:
                cp_loss = max(0, val_after - val_before)
                black_accuracies.append(calculate_accuracy(cp_loss))

            analyzed_moves.append({
                "ply": index + 1,
                "san": san_move,
                "turn": "white" if turn == chess.WHITE else "black",
                "fen": board.fen(),
                "best_move": best_move.uci() if best_move else "",
                "suggested_line": suggested_line_str, # <--- ADD THIS LINE
                "eval": val_after / 100.0 if abs(val_after) < 5000 else f"M{int(math.copysign(1, val_after) * (10000 - abs(val_after)))}",
                "classification": classify_move(val_before, val_after, turn),
                "time_taken": time_taken
            })

        analysis_results[game_id] = {
            "status": "completed",
            "summary": {
                "white_accuracy": round(sum(white_accuracies) / len(white_accuracies), 1) if white_accuracies else 100,
                "black_accuracy": round(sum(black_accuracies) / len(black_accuracies), 1) if black_accuracies else 100,
                "opening": opening_name
            },
            "moves": analyzed_moves
        }

    except Exception as e:
        analysis_results[game_id] = {"status": "failed", "error": str(e)}
    finally:
        await engine.quit()

@app.get("/")
async def serve_index():
    return FileResponse(os.path.join(BASE_DIR, "index.html"))

@app.post("/analyze")
async def start_analysis(payload: PgnRequest, background_tasks: BackgroundTasks):
    import uuid
    game_id = str(uuid.uuid4())[:8]
    background_tasks.add_task(run_analysis, game_id, payload.pgn)
    return {"game_id": game_id, "status": "queued"}

@app.get("/results/{game_id}")
async def get_results(game_id: str):
    if game_id not in analysis_results:
        raise HTTPException(status_code=404, detail="Analysis ID not found")
    return analysis_results[game_id]

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=int(os.environ.get("PORT", "8001")))
