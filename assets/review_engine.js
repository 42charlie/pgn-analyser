/* ChessCheck client-side review engine + Stockfish 19 Lite WASM worker bridge. */
(function (root) {
    "use strict";

    const START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";
    const PIECE_VALUES = { p: 1, n: 3, b: 3, r: 5, q: 9, k: 100 };

    const DEFAULT_CONFIG = {
        depth: 14,
        multipv: 3,
        threads: 1,
        hash_mb: 64,
        time_limit: 0,
        default_rating: 1500,
        book_plies: 20,
        opening_min_plies: 12,
        ep_k_anchors: [
            [400, 0.00200], [800, 0.00250], [1200, 0.00295], [1500, 0.00325],
            [1800, 0.00350], [2000, 0.00368], [2400, 0.00395], [2800, 0.00420]
        ],
        excellent_max: 0.02,
        good_max: 0.05,
        inaccuracy_max: 0.10,
        mistake_max: 0.20,
        caps2_k: 6.0,
        caps2_max_move_loss: 0.50,
        performance_slope: 34.4,
        expected_accuracy_anchors: [
            [400, 72.5], [800, 75.5], [1200, 78.0], [1600, 79.5],
            [2000, 80.5], [2400, 81.25], [2800, 81.8]
        ],
        brilliant_max_ep_loss: 0.02,
        great_max_ep_loss: 0.02,
        miss_min_ep_loss: 0.05,
        enable_tricky: false
    };

    class AnalysisCancelled extends Error {
        constructor() {
            super("Analysis cancelled");
            this.name = "AnalysisCancelled";
        }
    }

    function interp(anchors, x) {
        if (x <= anchors[0][0]) return anchors[0][1];
        if (x >= anchors[anchors.length - 1][0]) return anchors[anchors.length - 1][1];
        for (let i = 0; i < anchors.length - 1; i++) {
            const [x0, y0] = anchors[i];
            const [x1, y1] = anchors[i + 1];
            if (x >= x0 && x <= x1) return y0 + ((x - x0) / (x1 - x0)) * (y1 - y0);
        }
        return anchors[anchors.length - 1][1];
    }

    function epKForRating(rating, config) {
        return interp((config || DEFAULT_CONFIG).ep_k_anchors, Number(rating));
    }

    function expectedAccuracyForRating(rating, config) {
        return interp((config || DEFAULT_CONFIG).expected_accuracy_anchors, Number(rating));
    }

    function whiteEvalCp(ev, mateScore = 10000) {
        if (!ev) return 0;
        if (ev.mate !== null && ev.mate !== undefined) {
            const m = Number(ev.mate);
            return m ? Math.sign(m) * mateScore : mateScore;
        }
        return Math.trunc(ev.cp || 0);
    }

    function expectedPoints(ev, moverColor, rating, config) {
        config = config || DEFAULT_CONFIG;
        if (!ev) return 0.5;
        if (ev.mate !== null && ev.mate !== undefined) {
            const mate = Number(ev.mate);
            if (mate > 0) return moverColor === "w" ? 1.0 : 0.0;
            if (mate < 0) return moverColor === "b" ? 1.0 : 0.0;
        }
        const cpWhite = Number(ev.cp || 0);
        let cp = moverColor === "w" ? cpWhite : -cpWhite;
        cp = Math.max(-3000, Math.min(3000, cp));
        const k = epKForRating(rating, config);
        const z = -k * cp;
        if (z > 60) return 0;
        if (z < -60) return 1;
        return 1 / (1 + Math.exp(z));
    }

    function ratingThresholds(rating) {
        let win = 0.78 - (Number(rating) - 800) * 0.00004;
        win = Math.max(0.70, Math.min(0.80, win));
        return { win, lose: 1 - win };
    }

    function other(color) { return color === "w" ? "b" : "w"; }
    function squareFile(sq) { return sq.charCodeAt(0) - 97; }
    function squareRank(sq) { return parseInt(sq[1], 10) - 1; }
    function squareName(file, rank) { return String.fromCharCode(97 + file) + String(rank + 1); }
    function pieceValue(type) { return PIECE_VALUES[type] || 0; }

    function boardMapFromFen(fen) {
        const rows = fen.split(" ")[0].split("/");
        const map = {};
        for (let r = 0; r < 8; r++) {
            let file = 0;
            for (const ch of rows[r]) {
                if (ch >= "1" && ch <= "8") {
                    file += parseInt(ch, 10);
                } else {
                    const color = ch === ch.toUpperCase() ? "w" : "b";
                    const type = ch.toLowerCase();
                    map[squareName(file, 7 - r)] = { type, color };
                    file++;
                }
            }
        }
        return map;
    }

    function pathClear(map, from, to) {
        const f1 = squareFile(from), r1 = squareRank(from);
        const f2 = squareFile(to), r2 = squareRank(to);
        const df = Math.sign(f2 - f1), dr = Math.sign(r2 - r1);
        let f = f1 + df, r = r1 + dr;
        while (f !== f2 || r !== r2) {
            if (map[squareName(f, r)]) return false;
            f += df;
            r += dr;
        }
        return true;
    }

    function pieceAttacksSquare(map, from, to, piece) {
        if (!piece || from === to) return false;
        const df = squareFile(to) - squareFile(from);
        const dr = squareRank(to) - squareRank(from);
        const af = Math.abs(df), ar = Math.abs(dr);
        switch (piece.type) {
            case "p": return af === 1 && ar === 1 && (piece.color === "w" ? dr === 1 : dr === -1);
            case "n": return (af === 1 && ar === 2) || (af === 2 && ar === 1);
            case "k": return Math.max(af, ar) === 1;
            case "b": return af === ar && pathClear(map, from, to);
            case "r": return (df === 0 || dr === 0) && pathClear(map, from, to);
            case "q": return ((af === ar) || (df === 0 || dr === 0)) && pathClear(map, from, to);
            default: return false;
        }
    }

    function getAttackers(map, byColor, targetSq) {
        const out = [];
        for (const [sq, piece] of Object.entries(map)) {
            if (piece.color === byColor && pieceAttacksSquare(map, sq, targetSq, piece)) {
                out.push({ sq, piece });
            }
        }
        return out;
    }

    function isAttacked(map, byColor, targetSq) {
        for (const [sq, piece] of Object.entries(map)) {
            if (piece.color === byColor && pieceAttacksSquare(map, sq, targetSq, piece)) return true;
        }
        return false;
    }

    function seeCaptureGain(map, targetSq, sideToMove, depth = 0) {
        if (depth > 12) return 0;
        const target = map[targetSq];
        if (!target || target.color === sideToMove) return 0;
        const attackers = getAttackers(map, sideToMove, targetSq);
        if (!attackers.length) return 0;
        attackers.sort((a, b) => pieceValue(a.piece.type) - pieceValue(b.piece.type) || (a.sq < b.sq ? -1 : 1));
        const att = attackers[0];
        const capturedVal = pieceValue(target.type);
        const next = Object.assign({}, map);
        delete next[att.sq];
        next[targetSq] = Object.assign({}, att.piece);
        const oppGain = seeCaptureGain(next, targetSq, other(sideToMove), depth + 1);
        return Math.max(0, capturedVal - oppGain);
    }

    function materialValue(map, color) {
        let total = 0;
        for (const piece of Object.values(map)) {
            if (piece.color === color) total += pieceValue(piece.type);
        }
        return total;
    }

    function materialBalance(map, color) {
        return materialValue(map, color) - materialValue(map, other(color));
    }

    function hangingLoss(map, color) {
        const opp = other(color);
        const losses = [];
        for (const [sq, piece] of Object.entries(map)) {
            if (piece.color !== color || piece.type === "k") continue;
            if (isAttacked(map, opp, sq)) {
                const gain = seeCaptureGain(map, sq, opp);
                if (gain > 0) losses.push(gain);
            }
        }
        losses.sort((a, b) => b - a);
        return losses.slice(0, 6).reduce((a, b) => a + b, 0);
    }

    function isCaptureMove(move) {
        return !!(move && ((move.flags && (move.flags.includes("c") || move.flags.includes("e"))) || move.captured));
    }

    function isSimpleRecapture(boardBeforeMap, moveObj, lastMoveObj, lastMoveWasCapture) {
        if (!lastMoveObj) return false;
        if (!isCaptureMove(moveObj)) return false;
        if (moveObj.to !== lastMoveObj.to) return false;
        if (lastMoveWasCapture === false) return false;
        const victim = boardBeforeMap[moveObj.to];
        const capturer = boardBeforeMap[moveObj.from];
        if (!victim || !capturer) return false;
        return pieceValue(capturer.type) <= pieceValue(victim.type) + 1;
    }

    function isSacrifice(boardBeforeMap, moveObj, boardAfterMap, moverColor, rating, lastMoveObj, lastMoveWasCapture) {
        if (isSimpleRecapture(boardBeforeMap, moveObj, lastMoveObj, lastMoveWasCapture)) return false;
        const opp = other(moverColor);
        const delta = materialBalance(boardAfterMap, moverColor) - materialBalance(boardBeforeMap, moverColor);
        const movedPieceAfter = boardAfterMap[moveObj.to];
        const movedPieceBefore = boardBeforeMap[moveObj.from];
        let movedCaptureGain = 0;
        if (movedPieceAfter && movedPieceAfter.color === moverColor && isAttacked(boardAfterMap, opp, moveObj.to)) {
            const gain = seeCaptureGain(boardAfterMap, moveObj.to, opp);
            movedCaptureGain = Math.max(0, gain);
        }
        const netDelta = delta - movedCaptureGain;
        const movedValue = movedPieceBefore ? pieceValue(movedPieceBefore.type) : 0;
        const capturedPiece = boardBeforeMap[moveObj.to];
        const capturedValue = capturedPiece ? pieceValue(capturedPiece.type) : 0;

        if (isCaptureMove(moveObj) && movedValue >= capturedValue + 2 &&
            isAttacked(boardAfterMap, opp, moveObj.to) && movedCaptureGain > 0) {
            return true;
        }
        if (Number(rating) >= 1200) {
            if (movedValue >= 3 && netDelta <= -1) return true;
            if (netDelta <= -2) return true;
        } else if (netDelta <= -1) {
            return true;
        }

        // Match the server-side review engine: the pre-move position is the
        // mover's turn, so only post-move hanging material is evaluated here.
        const beforeHang = 0;
        let afterHang = hangingLoss(boardAfterMap, moverColor);
        if (movedCaptureGain > 0) afterHang = Math.max(0, afterHang - movedCaptureGain);
        if ((afterHang - beforeHang) + delta <= -1) return true;
        return false;
    }

    function baseClassification(isBest, epLoss, config) {
        if (isBest || epLoss <= 1e-9) return "Best";
        if (epLoss <= config.excellent_max) return "Excellent";
        if (epLoss <= config.good_max) return "Good";
        if (epLoss <= config.inaccuracy_max) return "Inaccuracy";
        if (epLoss <= config.mistake_max) return "Mistake";
        return "Blunder";
    }

    function onlyGoodMove(lines, moverColor, rating, config) {
        if (!lines || lines.length < 2) return false;
        const eps = lines.map((ln) => expectedPoints(ln.white_eval, moverColor, rating, config));
        const threshold = Math.max(0.08, Math.min(0.16, 0.10 + (Number(rating) - 1000) * 0.00004));
        return (eps[0] - eps[1]) >= threshold;
    }

    function classifyMove(params) {
        const config = params.config || DEFAULT_CONFIG;
        const boardBeforeMap = params.boardBeforeMap;
        const boardAfterMap = params.boardAfterMap;
        const moveObj = params.moveObj;
        const moveUci = params.moveUci;
        const linesBefore = params.linesBefore || [];
        const moverColor = params.moverColor;
        const rating = params.rating;
        const inBook = !!params.inBook;
        const lastMoveObj = params.lastMoveObj || null;
        const lastMoveWasCapture = params.lastMoveWasCapture;
        const bestMove = linesBefore.length ? linesBefore[0].move : null;
        const isBest = bestMove !== null && moveUci === bestMove;
        const epBefore = expectedPoints(params.evalBefore, moverColor, rating, config);
        const epAfter = expectedPoints(params.evalAfter, moverColor, rating, config);
        let epLoss = Math.max(0, epBefore - epAfter);
        if (isBest) epLoss = 0;

        const base = baseClassification(isBest, epLoss, config);
        const reasons = ["base:" + base, "ep_loss:" + epLoss.toFixed(4)];
        const tags = [];

        if (params.isCheckmateAfter) {
            return {
                classification: "Best",
                base_classification: "Best",
                ep_before: Number(epBefore.toFixed(6)),
                ep_after: Number(epBefore.toFixed(6)),
                ep_loss: 0,
                is_best: isBest,
                rank: isBest ? 1 : 0,
                tags: [],
                reasons: reasons.concat(["checkmate:best"])
            };
        }

        let nearlyBest = isBest || epLoss <= config.brilliant_max_ep_loss;
        if (!nearlyBest && linesBefore.length > 1) {
            const topEp = expectedPoints(linesBefore[0].white_eval, moverColor, rating, config);
            const ln = linesBefore[1];
            if (ln.move === moveUci) {
                const epMove = expectedPoints(ln.white_eval, moverColor, rating, config);
                if (topEp - epMove <= config.brilliant_max_ep_loss) nearlyBest = true;
            }
        }

        const winTh = ratingThresholds(rating).win;
        let brilliant = false;
        if (nearlyBest && !inBook) {
            const sac = isSacrifice(boardBeforeMap, moveObj, boardAfterMap, moverColor, rating, lastMoveObj, lastMoveWasCapture);
            if (sac) {
                tags.push("sacrifice");
                if (epAfter >= 0.50 && epBefore <= Math.max(0.95, winTh + 0.10)) {
                    brilliant = true;
                    reasons.push("brilliant:sacrifice");
                }
            }
        }

        let great = false;
        if (!brilliant && nearlyBest) {
            const loseTh = ratingThresholds(rating).lose;
            const forcedOrRecapture = (params.legalCount <= 1) ||
                isSimpleRecapture(boardBeforeMap, moveObj, lastMoveObj, lastMoveWasCapture);
            if (!forcedOrRecapture && isBest && epBefore > loseTh && epBefore < winTh &&
                epAfter > loseTh && onlyGoodMove(linesBefore, moverColor, rating, config)) {
                great = true;
                reasons.push("great:only_good_move");
            } else if (!forcedOrRecapture) {
                let turning = false;
                if (epBefore < winTh && epAfter >= winTh) {
                    turning = true;
                    reasons.push("great:equal_to_winning");
                } else if (epBefore <= loseTh && epAfter >= 0.45) {
                    turning = true;
                    reasons.push("great:losing_to_equal");
                } else if (epBefore <= loseTh && epAfter >= winTh) {
                    turning = true;
                    reasons.push("great:losing_to_winning");
                }
                if (turning && (epAfter - epBefore) >= 0.10) great = true;
            }
        }

        const tricky = false;

        let book = false;
        if (inBook && !brilliant && !great && !tricky && ["Best", "Excellent", "Good"].includes(base)) {
            book = true;
            reasons.push("book:opening_theory");
        }

        let miss = false;
        if (!brilliant && !great && !tricky && !book &&
            ["Inaccuracy", "Mistake", "Blunder"].includes(base) &&
            epBefore >= winTh && epAfter < winTh && epLoss >= config.miss_min_ep_loss) {
            miss = true;
            reasons.push("miss:failed_to_capitalize_win");
        }

        let label = base;
        if (brilliant) label = "Brilliant";
        else if (great) label = "Great";
        else if (tricky) label = "Tricky";
        else if (book) label = "Book";
        else if (miss) label = "Miss";

        let rank = 0;
        for (let i = 0; i < linesBefore.length; i++) {
            if (linesBefore[i].move === moveUci) { rank = i + 1; break; }
        }

        return {
            classification: label,
            base_classification: base,
            ep_before: Number(epBefore.toFixed(6)),
            ep_after: Number(epAfter.toFixed(6)),
            ep_loss: Number(epLoss.toFixed(6)),
            is_best: isBest,
            rank,
            tags: Array.from(new Set(tags)).sort(),
            reasons
        };
    }

    function moveAccuracyFromEpLoss(epLoss, config) {
        config = config || DEFAULT_CONFIG;
        const loss = Math.max(0, Math.min(config.caps2_max_move_loss, Number(epLoss)));
        return 100 * Math.exp(-config.caps2_k * loss);
    }

    function gameAccuracy(epLosses, config) {
        config = config || DEFAULT_CONFIG;
        if (!epLosses || !epLosses.length) return 100.0;
        const losses = epLosses.map((x) => Math.max(0, Math.min(config.caps2_max_move_loss, Number(x))));
        const meanLoss = losses.reduce((a, b) => a + b, 0) / losses.length;
        return Number((100 * Math.exp(-config.caps2_k * meanLoss)).toFixed(1));
    }

    function performanceRating(accuracy, ownRating, config) {
        config = config || DEFAULT_CONFIG;
        const expected = expectedAccuracyForRating(ownRating, config);
        const perf = Number(ownRating) + config.performance_slope * (Number(accuracy) - expected);
        return Math.round(Math.max(100, Math.min(3500, perf)));
    }

    function isEndgamePosition(map) {
        let queens = 0;
        let nonPawnMaterial = 0;
        let pieces = 0;
        for (const piece of Object.values(map)) {
            if (piece.type === "k") continue;
            if (piece.type === "q") queens++;
            if (piece.type !== "p") {
                nonPawnMaterial += pieceValue(piece.type);
                pieces++;
            }
        }
        if (nonPawnMaterial <= 13) return true;
        if (queens === 0 && nonPawnMaterial <= 24) return true;
        if (queens === 0 && pieces <= 6) return true;
        return false;
    }

    function assignPhases(boardsBeforeMaps, bookPlies, config) {
        config = config || DEFAULT_CONFIG;
        const lastBook = bookPlies.length ? Math.max.apply(null, bookPlies) : 0;
        const openingEnd = Math.min(28, Math.max(config.opening_min_plies, lastBook + 1));
        const phases = [];
        let endgameStarted = false;
        boardsBeforeMaps.forEach((map, i) => {
            if (isEndgamePosition(map)) endgameStarted = true;
            if (endgameStarted) phases.push("endgame");
            else if (i < openingEnd) phases.push("opening");
            else phases.push("middlegame");
        });
        return phases;
    }

    function phaseGrade(accuracy) {
        if (accuracy >= 97) return "Brilliant";
        if (accuracy >= 93) return "Great";
        if (accuracy >= 88) return "Best";
        if (accuracy >= 82) return "Excellent";
        if (accuracy >= 74) return "Good";
        if (accuracy >= 64) return "Inaccuracy";
        if (accuracy >= 52) return "Mistake";
        return "Blunder";
    }

    function normalizeBookFen(fen) {
        const parts = fen.split(" ");
        if (parts.length < 4) return fen;
        return parts[0] + " " + parts[1] + " " + parts[2] + " -";
    }

    let openingBookPromise = null;
    async function loadOpeningBook() {
        if (!openingBookPromise) {
            openingBookPromise = (async () => {
                const urls = [];
                try { urls.push(new URL("assets/opening.json", document.baseURI).href); } catch (e) {}
                try { urls.push(new URL("opening.json", document.baseURI).href); } catch (e) {}
                urls.push("/assets/opening.json", "/opening.json");
                for (const url of urls) {
                    try {
                        const res = await fetch(url);
                        if (!res.ok) continue;
                        const raw = await res.json();
                        const out = {};
                        Object.keys(raw).forEach((k) => { out[normalizeBookFen(k)] = raw[k]; });
                        if (Object.keys(out).length) return out;
                    } catch (e) {}
                }
                return {};
            })();
        }
        const book = await openingBookPromise;
        if (!book || !Object.keys(book).length) openingBookPromise = null;
        return book || {};
    }

    function openingFromBook(book, fen) {
        const val = book && book[normalizeBookFen(fen)];
        if (!val) return null;
        if (typeof val === "string") return { name: val, eco: null };
        return { name: val.name || "Standard Game", eco: val.eco || null };
    }

    function getOpeningInfo(afterFens, book) {
        let best = { name: "Standard Game", eco: null };
        for (const fen of afterFens) {
            const info = openingFromBook(book, fen);
            if (info) best = info;
        }
        return best;
    }

    function formatEval(ev) {
        if (!ev) return 0.0;
        if (ev.mate !== null && ev.mate !== undefined) {
            const m = Number(ev.mate);
            return (m < 0 ? "-" : "") + "M" + Math.abs(m);
        }
        return Number(((ev.cp || 0) / 100).toFixed(2));
    }

    function moverScoreKey(ev, moverColor) {
        if (!ev) return 0;
        if (ev.mate !== null && ev.mate !== undefined) {
            const m = Number(ev.mate);
            const positiveForWhite = m > 0;
            const goodForMover = moverColor === "w" ? positiveForWhite : !positiveForWhite;
            const val = 100000 - Math.abs(m) * 10;
            return goodForMover ? val : -val;
        }
        const cp = Number(ev.cp || 0);
        return moverColor === "w" ? cp : -cp;
    }

    function formatSuggestedLine(fen, pv) {
        if (!pv || !pv.length) return "";
        const temp = new root.Chess(fen);
        const parts = [];
        const limit = Math.min(pv.length, 8);
        for (let i = 0; i < limit; i++) {
            const u = pv[i];
            const turn = temp.turn();
            const fullmove = parseInt(temp.fen().split(" ")[5], 10) || 1;
            const mv = temp.move({ from: u.slice(0, 2), to: u.slice(2, 4), promotion: u[4] });
            if (!mv) break;
            if (turn === "w") parts.push(fullmove + ". " + mv.san);
            else if (i === 0) parts.push(fullmove + "... " + mv.san);
            else parts.push(mv.san);
        }
        return parts.join(" ");
    }

    function sanForUci(fen, uci) {
        if (!uci) return "";
        try {
            const temp = new root.Chess(fen);
            const mv = temp.move({ from: uci.slice(0, 2), to: uci.slice(2, 4), promotion: uci[4] });
            return mv ? mv.san : "";
        } catch (e) { return ""; }
    }

    function parseRating(value, fallback) {
        if (value === undefined || value === null) return fallback;
        const m = String(value).match(/\d+/);
        if (!m) return fallback;
        const r = parseInt(m[0], 10);
        if (!r || r <= 0) return fallback;
        return Math.max(100, Math.min(3500, r));
    }

    function parseClocks(pgn) {
        const clocks = [];
        const re = /%clk\s+(\d+):(\d+):(\d+(?:\.\d+)?)/g;
        let m;
        while ((m = re.exec(pgn)) !== null) {
            clocks.push(parseInt(m[1], 10) * 3600 + parseInt(m[2], 10) * 60 + parseFloat(m[3]));
        }
        return clocks;
    }

    function parseBaseTime(headers) {
        const tc = headers.TimeControl || "";
        let baseTime = null, increment = 0;
        if (tc.includes("+")) {
            const parts = tc.split("+");
            baseTime = parseInt(parts[0], 10);
            increment = parseInt(parts[1], 10) || 0;
            if (!Number.isFinite(baseTime)) baseTime = null;
        } else if (/^\d+$/.test(tc)) {
            baseTime = parseInt(tc, 10);
        }
        return { baseTime, increment };
    }

    function computeClockTimeline(history, headers, pgn) {
        const rawClocks = parseClocks(pgn);
        if (!rawClocks.length) return history.map(() => ({ w: null, b: null }));
        const { baseTime } = parseBaseTime(headers);
        const state = { w: baseTime, b: baseTime };
        return history.map((move, i) => {
            const color = move.color;
            if (rawClocks[i] !== undefined) state[color] = rawClocks[i];
            return { w: state.w, b: state.b };
        });
    }

    function computeTimeTaken(history, headers, pgn) {
        const tc = headers.TimeControl || "";
        let baseTime = null, increment = 0;
        if (tc.includes("+")) {
            const parts = tc.split("+");
            baseTime = parseInt(parts[0], 10);
            increment = parseInt(parts[1], 10) || 0;
            if (!Number.isFinite(baseTime)) baseTime = null;
        } else if (/^\d+$/.test(tc)) {
            baseTime = parseInt(tc, 10);
        }
        const clocks = parseClocks(pgn);
        const lastClock = { w: baseTime, b: baseTime };
        const times = [];
        for (let i = 0; i < history.length; i++) {
            const color = history[i].color;
            const current = clocks[i];
            let timeTaken = null;
            if (current !== undefined) {
                if (lastClock[color] !== null && lastClock[color] !== undefined) {
                    timeTaken = Math.max(0.1, lastClock[color] - current + increment);
                }
                lastClock[color] = current;
            }
            times.push(timeTaken);
        }
        return times;
    }

    class StockfishEngine {
        constructor() {
            this.worker = null;
            this.readyPromise = null;
            this.waiters = [];
            this.lineHandler = null;
            this.multipv = null;
            this.initialized = false;
        }

        _onMessage(ev) {
            let line = ev.data;
            if (Array.isArray(line)) line = line.join(" ");
            if (typeof line !== "string") line = String(line);
            if (this.lineHandler) {
                try { this.lineHandler(line); } catch (e) {}
            }
            if (this.waiters.length) {
                const remaining = [];
                for (const w of this.waiters) {
                    let matched = false;
                    try { matched = w.predicate(line); } catch (e) { matched = false; }
                    if (matched) w.resolve(line);
                    else remaining.push(w);
                }
                this.waiters = remaining;
            }
        }

        _onError(err) {
            const e = err instanceof Error ? err : new Error("Stockfish worker error");
            const waiters = this.waiters;
            this.waiters = [];
            waiters.forEach((w) => w.reject(e));
            if (this.worker) {
                try { this.worker.terminate(); } catch (e2) {}
            }
            this.worker = null;
            this.readyPromise = null;
            this.initialized = false;
            this.multipv = null;
            this.lineHandler = null;
        }

        _waitFor(predicate) {
            return new Promise((resolve, reject) => {
                this.waiters.push({ predicate, resolve, reject });
            });
        }

        _send(cmd) {
            if (!this.worker) throw new Error("Stockfish worker not started");
            this.worker.postMessage(cmd);
        }

        _withTimeout(promise, ms, message) {
            let timer = null;
            const timeout = new Promise((_, reject) => {
                timer = setTimeout(() => reject(new Error(message)), ms);
            });
            return Promise.race([promise, timeout]).finally(() => {
                if (timer) clearTimeout(timer);
            });
        }

        async init() {
            if (this.initialized && this.worker) return;
            if (!this.readyPromise) {
                this.readyPromise = (async () => {
                    if (typeof Worker === "undefined") throw new Error("Web Workers are not supported in this browser");
                    this.worker = new Worker("/assets/stockfish/stockfish-19-lite-single.js");
                    this.worker.onmessage = (ev) => this._onMessage(ev);
                    this.worker.onerror = (err) => this._onError(err);
                    this._send("uci");
                    await this._withTimeout(this._waitFor((line) => line === "uciok"), 15000, "Stockfish WASM failed to start");
                    this._send("setoption name Hash value 16");
                    this._send("setoption name Threads value 1");
                    this._send("isready");
                    await this._withTimeout(this._waitFor((line) => line === "readyok"), 15000, "Stockfish WASM failed to become ready");
                    this.initialized = true;
                })();
            }
            try {
                await this.readyPromise;
            } catch (e) {
                this.terminate();
                throw e;
            }
        }

        async ensureMultipv(multipv) {
            await this.init();
            if (this.multipv === multipv) return;
            this._send("setoption name MultiPV value " + multipv);
            this._send("isready");
            await this._waitFor((line) => line === "readyok");
            this.multipv = multipv;
        }

        async newGame() {
            await this.init();
            this._send("ucinewgame");
            this._send("isready");
            await this._waitFor((line) => line === "readyok");
        }

        async analyze(fen, depth, timeLimit) {
            await this.init();
            const turn = fen.split(" ")[1] === "w" ? "w" : "b";
            const linesMap = new Map();
            let resolveBest = null;
            const bestPromise = new Promise((resolve) => { resolveBest = resolve; });
            this.lineHandler = (line) => {
                if (line.startsWith("info ")) {
                    const tokens = line.split(/\s+/);
                    let multipv = 1, scoreType = null, scoreVal = null, pvStart = -1;
                    for (let i = 0; i < tokens.length; i++) {
                        if (tokens[i] === "multipv") { multipv = parseInt(tokens[i + 1], 10) || 1; }
                        else if (tokens[i] === "score" && tokens[i + 1] === "cp") { scoreType = "cp"; scoreVal = parseInt(tokens[i + 2], 10); }
                        else if (tokens[i] === "score" && tokens[i + 1] === "mate") { scoreType = "mate"; scoreVal = parseInt(tokens[i + 2], 10); }
                        else if (tokens[i] === "pv") { pvStart = i + 1; break; }
                    }
                    if (scoreType !== null && pvStart > 0 && Number.isFinite(scoreVal)) {
                        const pv = tokens.slice(pvStart);
                        let whiteEval;
                        if (scoreType === "mate") {
                            whiteEval = { cp: null, mate: turn === "w" ? scoreVal : -scoreVal };
                        } else {
                            whiteEval = { cp: turn === "w" ? scoreVal : -scoreVal, mate: null };
                        }
                        linesMap.set(multipv, { move: pv[0], pv, white_eval: whiteEval });
                    }
                } else if (line.startsWith("bestmove")) {
                    if (resolveBest) {
                        const done = resolveBest;
                        resolveBest = null;
                        done(line);
                    }
                }
            };
            try {
                this._send("position fen " + fen);
                if (timeLimit && Number(timeLimit) > 0) {
                    this._send("go movetime " + Math.round(Number(timeLimit) * 1000));
                } else {
                    this._send("go depth " + Number(depth));
                }
                await bestPromise;
            } finally {
                this.lineHandler = null;
            }
            let lines = Array.from(linesMap.values());
            lines.sort((a, b) => {
                const ka = moverScoreKey(a.white_eval, turn);
                const kb = moverScoreKey(b.white_eval, turn);
                if (kb !== ka) return kb - ka;
                return a.move < b.move ? -1 : (a.move > b.move ? 1 : 0);
            });
            return lines;
        }

        stop() {
            if (this.worker) {
                try { this.worker.postMessage("stop"); } catch (e) {}
            }
        }

        terminate() {
            if (this.worker) {
                try { this.worker.terminate(); } catch (e) {}
            }
            this.worker = null;
            this.readyPromise = null;
            this.initialized = false;
            this.multipv = null;
            this.waiters = [];
            this.lineHandler = null;
        }
    }

    async function analyzePosition(fen, config) {
        config = Object.assign({}, DEFAULT_CONFIG, config || {});
        const g = new root.Chess(fen);
        const turn = fen.split(" ")[1] === "w" ? "w" : "b";
        if (g.in_checkmate()) {
            return {
                lines: [],
                best_move: null,
                white_eval: { cp: null, mate: turn === "w" ? -1 : 1 },
                suggested_line: ""
            };
        }
        if (g.in_stalemate() || g.insufficient_material() || g.in_draw()) {
            return {
                lines: [],
                best_move: null,
                white_eval: { cp: 0, mate: null },
                suggested_line: ""
            };
        }
        const engine = getEngine();
        await engine.ensureMultipv(config.multipv);
        const lines = await engine.analyze(fen, config.depth, config.time_limit);
        if (!lines.length) {
            return {
                lines: [],
                best_move: null,
                white_eval: { cp: 0, mate: null },
                suggested_line: ""
            };
        }
        return {
            lines,
            best_move: lines[0].move,
            white_eval: lines[0].white_eval,
            suggested_line: formatSuggestedLine(fen, lines[0].pv || [])
        };
    }

    let sharedEngine = null;
    function getEngine() {
        if (!sharedEngine) sharedEngine = new StockfishEngine();
        return sharedEngine;
    }

    function resetEngine() {
        if (sharedEngine) {
            sharedEngine.terminate();
            sharedEngine = null;
        }
    }

    async function analyzeGame(options) {
        const pgn = options.pgn;
        const config = Object.assign({}, DEFAULT_CONFIG, options.config || {});
        const onProgress = options.onProgress || (() => {});
        const isCancelled = options.isCancelled || (() => false);
        const startedAt = Date.now();

        if (typeof pgn !== "string" || !pgn.trim()) {
            throw new Error("Please paste a PGN game first");
        }
        if (pgn.length > 200000) {
            throw new Error("PGN is too large (max 200 KB)");
        }
        const game = new root.Chess();
        let loaded = false;
        try { loaded = game.load_pgn(pgn); } catch (e) { loaded = false; }
        const history = game.history({ verbose: true });
        if (!history || !history.length) {
            throw new Error("Invalid PGN. Please paste a standard PGN game");
        }
        const headers = game.header() || {};
        const variant = headers.Variant ? String(headers.Variant).trim() : "";
        if (variant && !/^(standard|from position|chess)$/i.test(variant)) {
            throw new Error("Unsupported chess variant: " + variant + ". Only standard chess is supported");
        }

        const startFen = (headers.SetUp === "1" && headers.FEN) ? headers.FEN : START_FEN;
        let temp;
        try { temp = new root.Chess(startFen); } catch (e) {
            throw new Error("Invalid starting FEN in PGN");
        }
        const beforeFens = [], afterFens = [], beforeMaps = [], afterMaps = [];
        const moveObjs = [], legalCounts = [], checkmateAfter = [];
        for (const hm of history) {
            const bFen = temp.fen();
            beforeFens.push(bFen);
            beforeMaps.push(boardMapFromFen(bFen));
            legalCounts.push(temp.moves().length);
            const made = temp.move({ from: hm.from, to: hm.to, promotion: hm.promotion });
            if (!made) throw new Error("Invalid move in PGN");
            const aFen = temp.fen();
            afterFens.push(aFen);
            afterMaps.push(boardMapFromFen(aFen));
            moveObjs.push(made);
            checkmateAfter.push(temp.in_checkmate());
        }

        const defaultRating = options.rating || config.default_rating;
        const whiteRating = parseRating(options.whiteRating || headers.WhiteElo, defaultRating);
        const blackRating = parseRating(options.blackRating || headers.BlackElo, defaultRating);
        const ratings = { w: whiteRating, b: blackRating };

        const book = options.openingBook || await loadOpeningBook();
        let openingInfo = getOpeningInfo(afterFens, book);
        if (openingInfo.name === "Standard Game" && headers.ECOUrl) {
            try {
                const slug = decodeURIComponent(String(headers.ECOUrl).split("/").filter(Boolean).pop() || "");
                if (slug) openingInfo = { name: slug.replace(/-/g, " "), eco: headers.ECO || null };
            } catch (e) {}
        }
        const bookPlies = [];
        for (let i = 0; i < moveObjs.length; i++) {
            if (i < config.book_plies && openingFromBook(book, afterFens[i])) bookPlies.push(i);
        }
        const bookSet = new Set(bookPlies);
        const phases = assignPhases(beforeMaps, bookPlies, config);
        const times = computeTimeTaken(history, headers, pgn);
        const clockTimeline = computeClockTimeline(history, headers, pgn);
        const totalMoves = moveObjs.length;

        function checkCancelled() {
            if (isCancelled()) throw new AnalysisCancelled();
        }

        function progress(completed, phase, currentSan) {
            const pct = totalMoves ? Number(((completed / totalMoves) * 100).toFixed(1)) : 0;
            onProgress({
                completed,
                total: totalMoves,
                percent: pct,
                phase,
                current_san: currentSan || null,
                elapsed: Number(((Date.now() - startedAt) / 1000).toFixed(1))
            });
        }

        checkCancelled();
        progress(0, "Loading Stockfish WASM", null);
        const engine = getEngine();
        await engine.ensureMultipv(config.multipv);
        await engine.newGame();
        checkCancelled();

        const stopWatcher = setInterval(() => {
            if (isCancelled()) engine.stop();
        }, 100);

        try {
            const positions = [startFen].concat(afterFens);
            const cache = {};
            const posResults = [];
            for (let idx = 0; idx < positions.length; idx++) {
                checkCancelled();
                const fen = positions[idx];
                let result = cache[fen];
                if (!result) {
                    const g = new root.Chess(fen);
                    if (g.in_checkmate()) {
                        const turn = fen.split(" ")[1] === "w" ? "w" : "b";
                        result = {
                            lines: [],
                            best_move: null,
                            white_eval: { cp: null, mate: turn === "w" ? -1 : 1 },
                            suggested_line: ""
                        };
                    } else if (g.in_stalemate() || g.insufficient_material() || g.in_draw()) {
                        result = {
                            lines: [],
                            best_move: null,
                            white_eval: { cp: 0, mate: null },
                            suggested_line: ""
                        };
                    } else {
                        const lines = await engine.analyze(fen, config.depth, config.time_limit);
                        if (!lines.length) {
                            result = {
                                lines: [],
                                best_move: null,
                                white_eval: { cp: 0, mate: null },
                                suggested_line: ""
                            };
                        } else {
                            result = {
                                lines,
                                best_move: lines[0].move,
                                white_eval: lines[0].white_eval,
                                suggested_line: formatSuggestedLine(fen, lines[0].pv || [])
                            };
                        }
                    }
                    cache[fen] = result;
                }
                posResults.push(result);
                checkCancelled();
                const completed = Math.min(idx, totalMoves);
                const curIdx = Math.min(Math.max(idx - 1, 0), totalMoves - 1);
                const curSan = moveObjs[curIdx] ? moveObjs[curIdx].san : null;
                progress(completed, "Analyzing", curSan);
            }
            checkCancelled();
            progress(totalMoves, "Classifying moves", null);

            const analyzedMoves = [];
            const epLosses = { w: [], b: [] };
            const phaseLosses = {
                w: { opening: [], middlegame: [], endgame: [] },
                b: { opening: [], middlegame: [], endgame: [] }
            };
            const counts = { w: {}, b: {} };

            for (let index = 0; index < moveObjs.length; index++) {
                checkCancelled();
                const before = posResults[index];
                const after = posResults[index + 1];
                const moveObj = moveObjs[index];
                const moverColor = history[index].color;
                const rating = ratings[moverColor];
                const moveUci = moveObj.from + moveObj.to + (moveObj.promotion || "");
                const linesBefore = before.lines || [];
                const evalBefore = before.white_eval;
                let evalAfter = after.white_eval;
                for (const ln of linesBefore) {
                    if (ln.move === moveUci) { evalAfter = ln.white_eval; break; }
                }
                const lastMoveObj = index > 0 ? moveObjs[index - 1] : null;
                const lastMoveWasCapture = lastMoveObj ? isCaptureMove(lastMoveObj) : null;
                const inBook = bookSet.has(index);

                const cls = classifyMove({
                    boardBeforeMap: beforeMaps[index],
                    boardAfterMap: afterMaps[index],
                    moveObj,
                    moveUci,
                    evalBefore,
                    evalAfter,
                    linesBefore,
                    moverColor,
                    rating,
                    inBook,
                    lastMoveObj,
                    lastMoveWasCapture,
                    legalCount: legalCounts[index],
                    isCheckmateAfter: checkmateAfter[index],
                    config
                });

                const epLoss = cls.ep_loss;
                const accuracyEpLoss = cls.classification === "Book" ? 0 : epLoss;
                const moveAcc = Number(moveAccuracyFromEpLoss(accuracyEpLoss, config).toFixed(1));
                epLosses[moverColor].push(accuracyEpLoss);
                phaseLosses[moverColor][phases[index]].push(accuracyEpLoss);
                counts[moverColor][cls.classification] = (counts[moverColor][cls.classification] || 0) + 1;

                const bestMove = before.best_move;
                const bestMoveSan = bestMove ? sanForUci(beforeFens[index], bestMove) : "";
                analyzedMoves.push({
                    ply: index + 1,
                    san: moveObj.san,
                    turn: moverColor === "w" ? "white" : "black",
                    from_square: moveObj.from,
                    to_square: moveObj.to,
                    fen: afterFens[index],
                    best_move: bestMove || "",
                    best_move_san: bestMoveSan,
                    suggested_line: before.suggested_line || "",
                    eval: formatEval(after.white_eval),
                    eval_before: formatEval(evalBefore),
                    eval_before_cp: whiteEvalCp(evalBefore),
                    eval_after_cp: whiteEvalCp(after.white_eval),
                    classification: cls.classification,
                    classification_reason: cls.reasons.length ? cls.reasons[cls.reasons.length - 1] : "",
                    base_classification: cls.base_classification,
                    ep_before: cls.ep_before,
                    ep_after: cls.ep_after,
                    ep_loss: cls.ep_loss,
                    move_accuracy: moveAcc,
                    rank: cls.rank,
                    tags: cls.tags,
                    reasons: cls.reasons,
                    phase: phases[index],
                    rating_used: rating,
                    is_book: inBook,
                    time_taken: times[index],
                    white_clock: clockTimeline[index] ? clockTimeline[index].w : null,
                    black_clock: clockTimeline[index] ? clockTimeline[index].b : null,
                    captured_piece: moveObj.captured ? ((moverColor === "w" ? "b" : "w") + moveObj.captured) : null
                });
            }

            const whiteAcc = gameAccuracy(epLosses.w, config);
            const blackAcc = gameAccuracy(epLosses.b, config);
            const whitePerf = performanceRating(whiteAcc, whiteRating, config);
            const blackPerf = performanceRating(blackAcc, blackRating, config);

            function phaseSummary(color) {
                const out = {};
                for (const phase of ["opening", "middlegame", "endgame"]) {
                    const losses = phaseLosses[color][phase];
                    if (losses.length) {
                        const acc = gameAccuracy(losses, config);
                        out[phase] = { accuracy: acc, grade: phaseGrade(acc), moves: losses.length };
                    } else {
                        out[phase] = { accuracy: null, grade: null, moves: 0 };
                    }
                }
                return out;
            }

            const keyClasses = new Set(["Brilliant", "Great", "Tricky", "Miss", "Blunder", "Mistake"]);
            const keyMoments = [];
            analyzedMoves.forEach((m) => {
                if (keyClasses.has(m.classification)) {
                    keyMoments.push({
                        ply: m.ply,
                        san: m.san,
                        turn: m.turn,
                        classification: m.classification,
                        ep_loss: m.ep_loss,
                        best_move_san: m.best_move_san,
                        phase: m.phase,
                        reason: m.reasons.length ? m.reasons[m.reasons.length - 1] : ""
                    });
                }
            });
            if (bookPlies.length) {
                const lastBookIdx = Math.max.apply(null, bookPlies);
                const lm = analyzedMoves[lastBookIdx];
                keyMoments.push({
                    ply: lm.ply,
                    san: lm.san,
                    turn: lm.turn,
                    classification: lm.classification,
                    ep_loss: lm.ep_loss,
                    best_move_san: lm.best_move_san,
                    phase: lm.phase,
                    reason: "last_book_move"
                });
            }
            keyMoments.sort((a, b) => a.ply - b.ply);

            return {
                status: "completed",
                progress: {
                    completed: totalMoves,
                    total: totalMoves,
                    percent: 100,
                    phase: "Completed",
                    current_san: null,
                    elapsed: Number(((Date.now() - startedAt) / 1000).toFixed(1))
                },
                summary: {
                    white_accuracy: whiteAcc,
                    black_accuracy: blackAcc,
                    white_performance: whitePerf,
                    black_performance: blackPerf,
                    white_rating: whiteRating,
                    black_rating: blackRating,
                    white_player: headers.White || "White",
                    black_player: headers.Black || "Black",
                    result: headers.Result || "",
                    white_phase: phaseSummary("w"),
                    black_phase: phaseSummary("b"),
                    white_classifications: counts.w,
                    black_classifications: counts.b,
                    opening: openingInfo.name,
                    opening_eco: openingInfo.eco,
                    key_moments: keyMoments,
                    last_book_ply: bookPlies.length ? Math.max.apply(null, bookPlies) + 1 : null,
                    engine: {
                        name: "Stockfish 19 Lite WASM",
                        depth: config.depth,
                        multipv: config.multipv,
                        threads: 1,
                        hash_mb: 16,
                        time_limit: config.time_limit
                    },
                    model: {
                        name: "Chess.com-style Classification V2 + CAPS2 approximation",
                        expected_points: "rating-conditioned logistic",
                        accuracy: "CAPS2-inspired: 100*exp(-" + config.caps2_k + "*mean_EP_loss)",
                        performance: "own_rating + " + config.performance_slope + "*(accuracy - expected_accuracy(own_rating))"
                    }
                },
                moves: analyzedMoves
            };
        } finally {
            clearInterval(stopWatcher);
        }
    }

    root.ChessReview = {
        DEFAULT_CONFIG,
        AnalysisCancelled,
        expectedPoints,
        classifyMove,
        gameAccuracy,
        moveAccuracyFromEpLoss,
        performanceRating,
        assignPhases,
        phaseGrade,
        loadOpeningBook,
        analyzeGame,
        analyzePosition,
        getEngine,
        resetEngine,
        boardMapFromFen,
        isSacrifice
    };
})(typeof window !== "undefined" ? window : globalThis);
