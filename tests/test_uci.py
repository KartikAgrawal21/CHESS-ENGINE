import io
import math
import os
import sys
import time

from board import Board
from uci import UCI

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools"))
from match import stats, sprt_llr, elo_from_score   # noqa: E402


def session(*commands, wait=0.0):
    out = io.StringIO()
    u = UCI(out=out)
    for c in commands:
        u.handle(c)
        if c.startswith("go"):
            time.sleep(wait)
    if u.thread:
        u.thread.join(10)
    return u, out.getvalue().splitlines()


def test_uci_handshake_lists_options():
    _, lines = session("uci", "isready")
    assert lines[0].startswith("id name") and "uciok" in lines and lines[-1] == "readyok"
    assert any("option name LMR type check" in ln for ln in lines)


def test_position_startpos_with_moves():
    u, _ = session("position startpos moves e2e4 e7e5 g1f3")
    b = Board()
    assert u.board.fen() == "rnbqkbnr/pppp1ppp/8/4p3/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2"


def test_position_fen_with_moves():
    u, _ = session("position fen 4k3/P7/8/8/8/8/8/4K3 w - - 0 1 moves a7a8q")
    assert u.board.fen().startswith("Q3k3/")


def test_illegal_move_reported():
    _, lines = session("position startpos moves e2e5")
    assert any("illegal move e2e5" in ln for ln in lines)


def test_setoption():
    u, _ = session("setoption name LMR value true", "setoption name Hash value 4")
    assert u.engine.options["LMR"] is True
    assert u.engine.tt.size < 100_000


def test_go_depth_gives_bestmove_and_info():
    _, lines = session("setoption name OwnBook value false",
                       "position fen 6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1", "go depth 3")
    assert any(ln.startswith("info depth 1") and "score mate 1" in ln for ln in lines)
    assert lines[-1] == "bestmove d1d8"


def test_go_infinite_then_stop():
    out = io.StringIO()
    u = UCI(out=out)
    u.handle("setoption name OwnBook value false")
    u.handle("go infinite")
    time.sleep(0.5)
    assert "bestmove" not in out.getvalue()
    u.handle("stop")
    assert out.getvalue().splitlines()[-1].startswith("bestmove ")


# ── match statistics ─────────────────────────────────────────────────────────

def test_elo_from_score():
    assert abs(elo_from_score(0.5)) < 1e-9
    assert abs(elo_from_score(0.75) - 190.85) < 0.1


def test_stats_interval_contains_estimate():
    st = stats(60, 20, 20)
    assert st["elo_lo"] < st["elo"] < st["elo_hi"]
    assert st["score"] == 0.7 and st["los"] > 0.99


def test_sprt_sign():
    assert sprt_llr(70, 20, 10, 0, 10) > 0        # clearly better -> towards H1
    assert sprt_llr(10, 20, 70, 0, 10) < 0
    assert sprt_llr(0, 10, 0, 0, 10) == 0.0
