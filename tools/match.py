#!/usr/bin/env python3
# =============================================================================
# tools/match.py — play UCI engines against each other and measure the result
# =============================================================================
#
# Methodology (see docs/TESTING.md):
#   * Every opening is played twice with colours reversed (a "game pair"), so
#     an unbalanced opening cannot favour one engine.
#   * Openings come from a file of FENs so games differ from each other.
#   * Both engines get the same time control; time used is reported.
#   * Games are adjudicated by this project's own Board (perft-verified):
#     mate, stalemate, threefold repetition, fifty moves, insufficient
#     material, plus a draw at --max-plies so no game runs forever.
#   * Results: W/D/L for engine A, Elo difference with a 95% interval, LOS,
#     and optionally an SPRT log-likelihood ratio.
#
# Examples
#   python tools/match.py --engine-a "python uci.py" --engine-b "python uci.py" \
#       --option-b LMR=false --games 100 --movetime 200 --concurrency 8
#   python tools/match.py --engine-a "python uci.py" \
#       --engine-b "python tools/legacy_uci.py /path/to/old" --tc 10+0.1
# =============================================================================

import argparse
import math
import os
import queue
import shlex
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from board import Board, WHITE                                    # noqa: E402
from movegen import legal_moves, is_in_check                       # noqa: E402
from notation import uci_to_move, format_move                      # noqa: E402

DEFAULT_OPENINGS = os.path.join(ROOT, "tools", "openings.txt")


# ── UCI engine process ───────────────────────────────────────────────────────

class UciEngine:
    def __init__(self, cmd, options, name):
        self.name = name
        self.movetime = None
        self.proc = subprocess.Popen(
            shlex.split(cmd, posix=(os.name != "nt")), cwd=ROOT,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.lines = queue.Queue()
        threading.Thread(target=self._reader, daemon=True).start()
        self.send("uci")
        self.supported = set()
        for line in self._until("uciok", 30):
            if line.startswith("option name "):
                self.supported.add(line[12:].split(" type ")[0].lower())
        if "ownbook" in self.supported:
            self.send("setoption name OwnBook value false")
        for k, v in options.items():
            self.send(f"setoption name {k} value {v}")
        self.ready()

    def _reader(self):
        for line in self.proc.stdout:
            self.lines.put(line.strip())
        self.lines.put(None)

    def send(self, text):
        self.proc.stdin.write(text + "\n")
        self.proc.stdin.flush()

    def _until(self, prefix, timeout):
        out = []
        deadline = time.monotonic() + timeout
        while True:
            line = self.lines.get(timeout=max(0.01, deadline - time.monotonic()))
            if line is None:
                raise RuntimeError(f"{self.name} exited")
            out.append(line)
            if line.startswith(prefix):
                return out

    def ready(self):
        self.send("isready")
        self._until("readyok", 30)

    def new_game(self):
        self.send("ucinewgame")
        self.ready()

    def best_move(self, start_fen, moves, go_args, timeout):
        pos = f"position fen {start_fen}"
        if moves:
            pos += " moves " + " ".join(moves)
        self.send(pos)
        self.send("go " + go_args)
        lines = self._until("bestmove", timeout)
        return lines[-1].split()[1]

    def quit(self):
        try:
            self.send("quit")
            self.proc.wait(5)
        except Exception:
            self.proc.kill()


# ── One game ─────────────────────────────────────────────────────────────────

def play_game(white, black, fen, args):
    """Returns (result '1-0' / '0-1' / '1/2-1/2', reason, san_moves, times)."""
    board = Board(fen)
    moves, sans = [], []
    clocks = {WHITE: args.base, -WHITE: args.base}
    used = {WHITE: 0.0, -WHITE: 0.0}
    nmoves = {WHITE: 0, -WHITE: 0}
    for eng in (white, black):
        eng.new_game()

    while True:
        side = board.turn
        if not legal_moves(board):
            if is_in_check(board, side):
                return ("0-1" if side == WHITE else "1-0"), "checkmate", sans, used, nmoves
            return "1/2-1/2", "stalemate", sans, used, nmoves
        if board.repetition_count() >= 2:
            return "1/2-1/2", "threefold repetition", sans, used, nmoves
        if board.halfmove >= 100:
            return "1/2-1/2", "fifty-move rule", sans, used, nmoves
        if board.is_insufficient_material():
            return "1/2-1/2", "insufficient material", sans, used, nmoves
        if len(moves) >= args.max_plies:
            return "1/2-1/2", "max plies", sans, used, nmoves

        eng = white if side == WHITE else black
        if args.nodes:
            go = f"nodes {args.nodes}"
            timeout = 600
        elif args.movetime:
            mt = eng.movetime or args.movetime
            go = f"movetime {mt}"
            timeout = mt / 1000 * 20 + 30
        else:
            go = (f"wtime {int(clocks[WHITE] * 1000)} btime {int(clocks[-WHITE] * 1000)} "
                  f"winc {int(args.inc * 1000)} binc {int(args.inc * 1000)}")
            timeout = clocks[side] + 30
        t = time.perf_counter()
        try:
            text = eng.best_move(fen, moves, go, timeout)
        except (queue.Empty, RuntimeError):
            return ("0-1" if side == WHITE else "1-0"), f"{eng.name} unresponsive", sans, used, nmoves
        dt = time.perf_counter() - t
        if args.warn_slow and dt > args.warn_slow:
            print(f"SLOW {dt:.1f}s {eng.name} [{go}] fen {fen} moves {' '.join(moves)}",
                  file=sys.stderr, flush=True)
        used[side] += dt
        nmoves[side] += 1
        if not args.movetime and not args.nodes:
            clocks[side] -= dt
            if clocks[side] < 0:
                return ("0-1" if side == WHITE else "1-0"), f"{eng.name} lost on time", sans, used, nmoves
            clocks[side] += args.inc

        move = uci_to_move(text, board)
        if move is None:
            return ("0-1" if side == WHITE else "1-0"), f"{eng.name} illegal move {text}", sans, used, nmoves
        before = board.copy()
        board.make_move(move)
        sans.append(format_move(before, move, board))
        moves.append(text)


# ── Statistics ───────────────────────────────────────────────────────────────

def elo_from_score(s):
    s = min(max(s, 1e-6), 1 - 1e-6)
    return -400 * math.log10(1 / s - 1)


def stats(w, d, l):
    """Elo difference, 95% interval and LOS from engine A's W/D/L."""
    n = w + d + l
    if n == 0:
        return None
    s = (w + 0.5 * d) / n
    var = (w * (1 - s) ** 2 + d * (0.5 - s) ** 2 + l * (0 - s) ** 2) / n
    se = math.sqrt(var / n)
    lo, hi = s - 1.96 * se, s + 1.96 * se
    los = 0.5 * (1 + math.erf((w - l) / math.sqrt(2 * (w + l)))) if w + l else 0.5
    # An interval edge at or beyond a 0% / 100% score has no finite Elo.
    elo_lo = elo_from_score(lo) if lo > 0 else -math.inf
    elo_hi = elo_from_score(hi) if hi < 1 else math.inf
    return {"n": n, "score": s, "elo": elo_from_score(s),
            "elo_lo": elo_lo, "elo_hi": elo_hi, "los": los}


def sprt_llr(w, d, l, elo0, elo1):
    """
    Generalised SPRT log-likelihood ratio (normal approximation, as used by
    Fishtest's trinomial model). H0: Elo = elo0, H1: Elo = elo1.
    """
    n = w + d + l
    if n == 0 or w + l == 0:
        return 0.0
    s = (w + 0.5 * d) / n
    var = (w * (1 - s) ** 2 + d * (0.5 - s) ** 2 + l * s ** 2) / n
    if var <= 0:
        return 0.0
    s0 = 1 / (1 + 10 ** (-elo0 / 400))
    s1 = 1 / (1 + 10 ** (-elo1 / 400))
    return n * (s1 - s0) * (2 * s - s0 - s1) / (2 * var)


# ── Match driver ─────────────────────────────────────────────────────────────

def load_openings(path):
    with open(path) as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.startswith("#")]


def parse_options(pairs):
    out = {}
    for p in pairs or []:
        k, _, v = p.partition("=")
        out[k] = v
    return out


def write_pgn(f, lock, white, black, fen, result, reason, sans, round_no):
    board = Board(fen)
    lines = [f'[Event "tools/match.py"]', f'[Round "{round_no}"]',
             f'[White "{white}"]', f'[Black "{black}"]', f'[Result "{result}"]',
             f'[FEN "{fen}"]', '[SetUp "1"]', f'[Termination "{reason}"]', ""]
    num, side = board.fullmove, board.turn
    text = [] if side == WHITE else [f"{num}..."]
    for san in sans:
        if side == WHITE:
            text.append(f"{num}.")
        text.append(san)
        if side != WHITE:
            num += 1
        side = -side
    text.append(result)
    with lock:
        f.write("\n".join(lines) + "\n" + " ".join(text) + "\n\n")
        f.flush()


def main():
    ap = argparse.ArgumentParser(description="UCI engine match with statistics")
    ap.add_argument("--engine-a", required=True)
    ap.add_argument("--engine-b", required=True)
    ap.add_argument("--name-a", default="A")
    ap.add_argument("--name-b", default="B")
    ap.add_argument("--option-a", action="append", help="UCI option Name=value")
    ap.add_argument("--option-b", action="append")
    ap.add_argument("--games", type=int, default=100, help="total games (even)")
    ap.add_argument("--movetime", type=int, help="ms per move")
    ap.add_argument("--movetime-b", type=int, help="ms per move for engine B (time odds)")
    ap.add_argument("--nodes", type=int, help="node budget per move (equal-work matches)")
    ap.add_argument("--tc", default="10+0.1", help="base+inc seconds (if no --movetime)")
    ap.add_argument("--openings", default=DEFAULT_OPENINGS)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--max-plies", type=int, default=300)
    ap.add_argument("--warn-slow", type=float, default=0,
                    help="print the position of any move slower than this many seconds")
    ap.add_argument("--sprt", nargs=2, type=float, metavar=("ELO0", "ELO1"))
    ap.add_argument("--pgn", help="write games to this PGN file")
    args = ap.parse_args()
    base, _, inc = args.tc.partition("+")
    args.base, args.inc = float(base), float(inc or 0)

    openings = load_openings(args.openings)
    pairs = args.games // 2
    jobs = [(i, openings[i % len(openings)]) for i in range(pairs)]
    opt_a, opt_b = parse_options(args.option_a), parse_options(args.option_b)

    results = {"w": 0, "d": 0, "l": 0}
    reasons = {}
    time_used = {"A": [0.0, 0], "B": [0.0, 0]}
    lock = threading.Lock()
    pgn = open(args.pgn, "w") if args.pgn else None
    stop = threading.Event()
    t0 = time.time()

    def run_pair(job):
        idx, fen = job
        if stop.is_set():
            return
        a = UciEngine(args.engine_a, opt_a, args.name_a)
        b = UciEngine(args.engine_b, opt_b, args.name_b)
        b.movetime = args.movetime_b
        try:
            for a_white in (True, False):
                white, black = (a, b) if a_white else (b, a)
                result, reason, sans, used, nm = play_game(white, black, fen, args)
                a_side = WHITE if a_white else -WHITE
                with lock:
                    if result == "1/2-1/2":
                        results["d"] += 1
                    elif (result == "1-0") == a_white:
                        results["w"] += 1
                    else:
                        results["l"] += 1
                    reasons[reason] = reasons.get(reason, 0) + 1
                    time_used["A"][0] += used[a_side]; time_used["A"][1] += nm[a_side]
                    time_used["B"][0] += used[-a_side]; time_used["B"][1] += nm[-a_side]
                    w, d, l = results["w"], results["d"], results["l"]
                    st = stats(w, d, l)
                    line = (f"[{w + d + l}/{2 * pairs}] {args.name_a} vs {args.name_b}: "
                            f"+{w} ={d} -{l}  score {st['score']:.3f}  "
                            f"Elo {st['elo']:+.0f} [{st['elo_lo']:+.0f}, {st['elo_hi']:+.0f}]")
                    if args.sprt:
                        llr = sprt_llr(w, d, l, *args.sprt)
                        lo_b, hi_b = math.log(0.05 / 0.95), math.log(0.95 / 0.05)
                        line += f"  LLR {llr:+.2f} ({lo_b:.2f}, {hi_b:.2f})"
                        if llr >= hi_b or llr <= lo_b:
                            stop.set()
                    print(line, flush=True)
                if pgn:
                    write_pgn(pgn, lock, white.name, black.name, fen, result, reason, sans, idx + 1)
        finally:
            a.quit()
            b.quit()

    with ThreadPoolExecutor(max_workers=args.concurrency) as ex:
        list(ex.map(run_pair, jobs))

    w, d, l = results["w"], results["d"], results["l"]
    st = stats(w, d, l)
    print("\n=== Result ===")
    print(f"{args.name_a} vs {args.name_b}: {w + d + l} games  +{w} ={d} -{l}")
    if st and (w + d == 0 or l + d == 0):
        print(f"Score {st['score']:.3f}: every game went one way, so the Elo difference "
              f"cannot be estimated (only that it is large). LOS {st['los']:.1%}")
    elif st:
        print(f"Score {st['score']:.3f}   Elo difference {st['elo']:+.1f} "
              f"(95% CI {st['elo_lo']:+.1f} .. {st['elo_hi']:+.1f})   LOS {st['los']:.1%}")
    if args.sprt:
        llr = sprt_llr(w, d, l, *args.sprt)
        verdict = ("H1 accepted (improvement)" if llr >= math.log(19) else
                   "H0 accepted (no improvement)" if llr <= -math.log(19) else "inconclusive")
        print(f"SPRT [{args.sprt[0]}, {args.sprt[1]}]: LLR {llr:+.2f} -> {verdict}")
    for side, (secs, n) in time_used.items():
        name = args.name_a if side == "A" else args.name_b
        print(f"{name}: average {secs / max(1, n):.2f} s/move over {n} moves")
    print("Terminations:", ", ".join(f"{k}: {v}" for k, v in sorted(reasons.items())))
    print(f"Wall time {time.time() - t0:.0f} s")
    if pgn:
        pgn.close()


if __name__ == "__main__":
    main()
