#!/usr/bin/env python3
# =============================================================================
# uci.py — Universal Chess Interface front end
# =============================================================================
#
# UCI is a text protocol over stdin/stdout between a GUI (Arena, Cute Chess,
# BanksiaGUI, ...) and an engine. The GUI owns the game; the engine only
# answers "what would you play here?".
#
#   GUI -> engine                      engine -> GUI
#   uci                                id name ... / option ... / uciok
#   isready                            readyok
#   setoption name Hash value 64
#   ucinewgame
#   position startpos moves e2e4 e7e5
#   go wtime 60000 btime 60000         info depth 5 score cp 31 ... pv ...
#                                      bestmove g1f3
#   stop                               (search ends early, bestmove is sent)
#   quit
#
# The search runs in a background thread so that "stop" and "isready" are
# answered while it thinks. Extra commands for humans: d (show board),
# perft N, bench.
# =============================================================================

import sys
import threading

from board import Board, START_FEN
from engine import Engine, DEFAULT_OPTIONS, uci_score
from notation import move_to_uci, uci_to_move

ENGINE_NAME = "CHESS-ENGINE (Python)"
ENGINE_AUTHOR = "Kartik Agrawal"


class UCI:
    def __init__(self, out=sys.stdout):
        self.out = out
        self.lock = threading.Lock()
        self.engine = Engine()
        self.board = Board()
        self.thread = None

    # ── I/O ──────────────────────────────────────────────────────────────────

    def send(self, line):
        with self.lock:
            self.out.write(line + "\n")
            self.out.flush()

    def run(self, stream=sys.stdin):
        for line in stream:
            if not self.handle(line.strip()):
                break
        self.stop_search()

    # ── Commands ─────────────────────────────────────────────────────────────

    def handle(self, line):
        """Process one command. Returns False on 'quit'."""
        if not line:
            return True
        cmd, _, rest = line.partition(" ")
        if cmd == "uci":
            self.send(f"id name {ENGINE_NAME}")
            self.send(f"id author {ENGINE_AUTHOR}")
            self.send("option name Hash type spin default 32 min 1 max 1024")
            for name, default in DEFAULT_OPTIONS.items():
                self.send(f"option name {name} type check default {str(default).lower()}")
            self.send("uciok")
        elif cmd == "isready":
            self.send("readyok")
        elif cmd == "setoption":
            self.set_option(rest)
        elif cmd == "ucinewgame":
            self.stop_search()
            self.engine.new_game()
            self.board = Board()
        elif cmd == "position":
            self.stop_search()
            self.set_position(rest)
        elif cmd == "go":
            self.go(rest)
        elif cmd == "stop":
            self.stop_search()
        elif cmd == "quit":
            return False
        elif cmd == "d":
            self.board.display()
            self.send(f"Fen: {self.board.fen()}")
        elif cmd == "perft":
            from perft import divide
            counts = divide(self.board, int(rest or 1))
            for mv in sorted(counts):
                self.send(f"{mv}: {counts[mv]}")
            self.send(f"Nodes: {sum(counts.values())}")
        elif cmd == "bench":
            from bench import run_bench
            run_bench(depth=int(rest) if rest else None, out=self.send)
        else:
            self.send(f"info string unknown command: {line}")
        return True

    def set_option(self, rest):
        # "name <Name with spaces> value <value>"
        if not rest.startswith("name "):
            return
        body = rest[5:]
        name, _, value = body.partition(" value ")
        name, value = name.strip(), value.strip()
        if name.lower() == "hash":
            self.engine.tt.resize(max(1, min(1024, int(value))))
            return
        for opt in self.engine.options:
            if opt.lower() == name.lower():
                self.engine.options[opt] = value.lower() == "true"
                return
        self.send(f"info string unknown option: {name}")

    def set_position(self, rest):
        tokens = rest.split()
        if not tokens:
            return
        if tokens[0] == "startpos":
            board, i = Board(START_FEN), 1
        elif tokens[0] == "fen":
            end = tokens.index("moves") if "moves" in tokens else len(tokens)
            try:
                board = Board(" ".join(tokens[1:end]))
            except ValueError as e:
                self.send(f"info string bad fen: {e}")
                return
            i = end
        else:
            return
        if i < len(tokens) and tokens[i] == "moves":
            for text in tokens[i + 1:]:
                move = uci_to_move(text, board)
                if move is None:
                    self.send(f"info string illegal move {text}")
                    break
                board.make_move(move)
        self.board = board

    def go(self, rest):
        self.stop_search()
        tokens = rest.split()
        params = {}
        int_keys = {"wtime", "btime", "winc", "binc", "movestogo",
                    "depth", "nodes", "movetime"}
        for i, tok in enumerate(tokens):
            if tok in int_keys and i + 1 < len(tokens):
                params[tok] = int(tokens[i + 1])
            elif tok == "infinite":
                params["infinite"] = True
        board = self.board.copy()

        def work():
            move = self.engine.search(board, info=self.send_info, **params)
            if params.get("infinite"):
                self.engine.stop_event.wait()   # UCI: wait for "stop"
            self.send(f"bestmove {move_to_uci(move) if move else '0000'}")

        self.thread = threading.Thread(target=work, daemon=True)
        self.thread.start()

    def send_info(self, i):
        pv = " ".join(move_to_uci(m) for m in i["pv"])
        self.send(f"info depth {i['depth']} seldepth {i['seldepth']} "
                  f"score {uci_score(i['score'])} nodes {i['nodes']} "
                  f"nps {i['nps']} time {int(i['time'] * 1000)} "
                  f"hashfull {i['hashfull']} pv {pv}")

    def stop_search(self):
        if self.thread is not None and self.thread.is_alive():
            self.engine.stop()
            self.thread.join()
        self.thread = None


def main():
    UCI().run()


if __name__ == "__main__":
    main()
