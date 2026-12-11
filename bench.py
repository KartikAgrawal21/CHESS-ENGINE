#!/usr/bin/env python3
# =============================================================================
# bench.py — fixed-depth search over fixed positions
# =============================================================================
#
# Two uses:
#   1. Speed: nodes per second on a fixed workload (compare before/after an
#      optimisation on the same machine).
#   2. Signature: the total node count is deterministic. If a change is meant
#      to be a pure speed-up, the node count must not change; if it changes,
#      the search behaves differently and must be tested by playing games.
#
# Usage:  python bench.py [depth]          (default depth 4)
#         python bench.py 4 --profile      (cProfile the run, top functions)
# =============================================================================

import argparse
import time

from board import Board
from engine import Engine
from movegen import legal_moves
from evaluation import evaluate

BENCH_DEPTH = 4

BENCH_FENS = [
    "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 7",
    "r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10",
    "2rr3k/pp3pp1/1nnqbN1p/3pN3/2pP4/2P3Q1/PPB4P/R4RK1 w - - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    "6k1/5pp1/7p/8/3P4/2K5/5PPP/8 w - - 0 1",
    "r1b2rk1/2q1bppp/p2p1n2/np2p3/3PP3/5N1P/PPBN1PP1/R1BQR1K1 w - - 0 12",
]


def run_bench(depth=None, out=print, options=None):
    depth = depth or BENCH_DEPTH
    opts = {"OwnBook": False}
    opts.update(options or {})
    total_nodes = 0
    total_time = 0.0
    probes = hits = 0
    for fen in BENCH_FENS:
        engine = Engine(options=opts)
        board = Board(fen)
        t = time.perf_counter()
        engine.search(board, depth=depth)
        total_time += time.perf_counter() - t
        total_nodes += engine.nodes
        probes += engine.tt.probes
        hits += engine.tt.hits
    nps = int(total_nodes / total_time) if total_time else 0
    out(f"bench depth {depth}: {total_nodes} nodes  {total_time:.2f} s  "
        f"{nps} nps  TT hit rate {hits / max(1, probes):.1%}")
    return total_nodes, total_time, nps


def micro():
    """Cost of the basic operations, in microseconds per call."""
    board = Board(BENCH_FENS[1])
    rows = []
    for name, fn in [("evaluate", lambda: evaluate(board)),
                     ("legal_moves", lambda: legal_moves(board))]:
        n = 2000
        t = time.perf_counter()
        for _ in range(n):
            fn()
        rows.append((name, (time.perf_counter() - t) / n * 1e6))
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("depth", type=int, nargs="?", default=BENCH_DEPTH)
    ap.add_argument("--profile", action="store_true")
    args = ap.parse_args()
    if args.profile:
        import cProfile
        import pstats
        prof = cProfile.Profile()
        prof.runcall(run_bench, args.depth)
        pstats.Stats(prof).sort_stats("tottime").print_stats(12)
    else:
        run_bench(args.depth)
        for name, us in micro():
            print(f"  {name:12s} {us:8.1f} us/call (Kiwipete)")


if __name__ == "__main__":
    main()
