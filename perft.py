#!/usr/bin/env python3
# =============================================================================
# perft.py — count leaf nodes of the legal move tree (move generator test)
# =============================================================================
#
# perft(depth) = number of legal move sequences of exactly `depth` plies.
# Published perft numbers exist for many positions; if ours match, the move
# generator (including castling, en passant and promotions) is correct.
#
# divide(depth) prints the perft count below each root move. When a total is
# wrong, compare divide output with a trusted engine to find the bad branch.
#
# Usage:
#   python perft.py 4                         # start position, depth 4
#   python perft.py 3 --fen "<fen>" --divide
# =============================================================================

import argparse
import time

from board import Board, START_FEN
from movegen import legal_moves
from notation import move_to_uci


def perft(board, depth):
    if depth == 0:
        return 1
    moves = legal_moves(board)
    if depth == 1:
        return len(moves)
    nodes = 0
    for move in moves:
        board.make_move(move)
        nodes += perft(board, depth - 1)
        board.unmake_move()
    return nodes


def divide(board, depth):
    """Return {uci_move: perft(depth-1)} for every legal root move."""
    result = {}
    for move in legal_moves(board):
        board.make_move(move)
        result[move_to_uci(move)] = perft(board, depth - 1)
        board.unmake_move()
    return result


def main():
    ap = argparse.ArgumentParser(description="Perft / divide")
    ap.add_argument("depth", type=int)
    ap.add_argument("--fen", default=START_FEN)
    ap.add_argument("--divide", action="store_true")
    args = ap.parse_args()

    board = Board(args.fen)
    t0 = time.perf_counter()
    if args.divide:
        counts = divide(board, args.depth)
        for mv in sorted(counts):
            print(f"{mv}: {counts[mv]}")
        total = sum(counts.values())
    else:
        total = perft(board, args.depth)
    dt = time.perf_counter() - t0
    print(f"\nNodes: {total}  Time: {dt:.2f}s  NPS: {total / max(dt, 1e-9):,.0f}")


if __name__ == "__main__":
    main()
