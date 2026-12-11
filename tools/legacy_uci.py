#!/usr/bin/env python3
# =============================================================================
# tools/legacy_uci.py — UCI wrapper around the ORIGINAL engine (tag v0-baseline)
# =============================================================================
#
# Lets the original engine play matches against the current one, so progress
# is measured against where the project started.
#
#   git worktree add .baseline v0-baseline
#   python tools/match.py --engine-a "python uci.py" \
#       --engine-b "python tools/legacy_uci.py .baseline" --movetime 1000
#
# The original code is used unchanged (including its known bugs). The only
# thing added is time control, which it never had: this wrapper repeats the
# original root loop for depth 1, 2, 3 ... and stops starting new depths when
# the next one is predicted not to fit in the budget. The original search can
# not be interrupted mid-iteration, so it may overrun; tools/match.py reports
# the average time each side actually used.
# =============================================================================

import os
import sys
import time

OLD = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else ".baseline")
sys.path.insert(0, OLD)

from board import (Board, EMPTY, WHITE, BLACK, PIECE_SYMBOLS,   # noqa: E402
                   QUEEN, ROOK, BISHOP, KNIGHT)
from movegen import legal_moves                                  # noqa: E402
from engine import Engine, INF, move_score                       # noqa: E402

PROMO = {"q": QUEEN, "r": ROOK, "b": BISHOP, "n": KNIGHT}
PROMO_CHAR = {v: k for k, v in PROMO.items()}
SYMBOL = {v: k for k, v in PIECE_SYMBOLS.items()}


def board_from_fen(fen):
    parts = fen.split()
    b = Board()
    b.squares = [EMPTY] * 64
    r = c = 0
    for ch in parts[0]:
        if ch == "/":
            r, c = r + 1, 0
        elif ch.isdigit():
            c += int(ch)
        else:
            b.squares[r * 8 + c] = SYMBOL[ch]
            c += 1
    b.turn = WHITE if parts[1] == "w" else BLACK
    b.castling = {k: k in parts[2] for k in "KQkq"}
    b.en_passant = None if parts[3] == "-" else Board.from_name(parts[3])
    b.halfmove = int(parts[4]) if len(parts) > 4 else 0
    b.fullmove = int(parts[5]) if len(parts) > 5 else 1
    b.history = []
    return b


def to_uci(m):
    s = Board.name(m[0]) + Board.name(m[1])
    return s + PROMO_CHAR[m[2]] if m[2] else s


class Legacy:
    def __init__(self):
        self.engine = Engine(depth=64)
        self.engine.book.lookup = lambda *_: None     # matches supply openings
        self.board = board_from_fen("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
        self.engine.init_hash(self.board)

    def position(self, tokens):
        if tokens[0] == "startpos":
            fen, rest = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", tokens[1:]
        else:
            end = tokens.index("moves") if "moves" in tokens else len(tokens)
            fen, rest = " ".join(tokens[1:end]), tokens[end:]
        b = board_from_fen(fen)
        e = self.engine
        e.init_hash(b)
        for text in rest[1:] if rest and rest[0] == "moves" else []:
            promo = PROMO.get(text[4]) if len(text) == 5 else None
            move = (Board.from_name(text[:2]), Board.from_name(text[2:4]), promo)
            ep, cs = b.en_passant, dict(b.castling)
            cap = b.make_move(move)
            e._push_hash(b, move, cap, ep, cs)
        self.board = b

    def go(self, tokens):
        args = {tokens[i]: int(tokens[i + 1]) for i in range(len(tokens) - 1)
                if tokens[i] in ("wtime", "btime", "winc", "binc", "movetime", "depth", "movestogo")}
        if "movetime" in args:
            budget = args["movetime"] / 1000
        elif "wtime" in args:
            rem = (args["wtime"] if self.board.turn == WHITE else args["btime"]) / 1000
            inc = (args.get("winc", 0) if self.board.turn == WHITE else args.get("binc", 0)) / 1000
            budget = min(rem / args.get("movestogo", 30) + inc * 0.75, rem * 0.25)
        else:
            budget = None
        max_depth = args.get("depth", 64)
        print(f"bestmove {to_uci(self.search(budget, max_depth))}", flush=True)

    def search(self, budget, max_depth):
        # The original Engine.find_best_move root loop, plus a time check
        # between iterations.
        e, board = self.engine, self.board
        e.nodes = 0
        e.killers = [[] for _ in range(64)]
        moves = legal_moves(board)
        mate = e._find_mate_in_one(board, moves)
        if mate:
            return mate
        best_m = moves[0]
        start = time.perf_counter()
        last_dt = None
        for d in range(1, max_depth + 1):
            t = time.perf_counter()
            curr_best_m, curr_best_sc = moves[0], -INF
            alpha, beta = -INF, INF
            moves.sort(key=lambda m: move_score(board, m), reverse=True)
            for move in moves:
                ep, cs = board.en_passant, dict(board.castling)
                cap = board.make_move(move)
                e._push_hash(board, move, cap, ep, cs)
                score = -e.alpha_beta(board, d - 1, -beta, -alpha, 1)
                e._pop_hash()
                board.unmake_move()
                if score > curr_best_sc:
                    curr_best_sc, curr_best_m = score, move
                if score > alpha:
                    alpha = score
            best_m = curr_best_m
            dt = time.perf_counter() - t
            print(f"info depth {d} score cp {curr_best_sc} nodes {e.nodes}", flush=True)
            if budget is None:
                continue
            growth = dt / last_dt if last_dt and last_dt > 0.001 else 5.0
            last_dt = dt
            if time.perf_counter() - start + dt * growth > budget:
                break
        return best_m


def main():
    eng = Legacy()
    for line in sys.stdin:
        tokens = line.split()
        if not tokens:
            continue
        cmd = tokens[0]
        if cmd == "uci":
            print("id name CHESS-ENGINE v0-baseline\nid author Kartik Agrawal\nuciok", flush=True)
        elif cmd == "isready":
            print("readyok", flush=True)
        elif cmd == "ucinewgame":
            eng.engine.tt = {}
        elif cmd == "position":
            eng.position(tokens[1:])
        elif cmd == "go":
            eng.go(tokens[1:])
        elif cmd == "quit":
            break


if __name__ == "__main__":
    main()
