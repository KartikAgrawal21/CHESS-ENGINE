import threading
import time

import pytest

from board import Board
from engine import Engine, DEFAULT_OPTIONS, format_score, uci_score
from movegen import legal_moves
from notation import move_to_uci
from tt import TranspositionTable, EXACT, LOWER, MATE, score_to_tt, score_from_tt


def engine(**opts):
    o = {"OwnBook": False}
    o.update(opts)
    return Engine(options=o)


def test_mate_in_one():
    e = engine()
    b = Board("6k1/5ppp/8/8/8/8/5PPP/3R2K1 w - - 0 1")
    assert move_to_uci(e.search(b, depth=3)) == "d1d8"
    assert format_score(e.last_info["score"]) == "M1"


def test_mate_in_two_wac001():
    # Qg6 is a quiet queen sacrifice, so LMR searches it shallower: with LMR
    # the mate appears at depth 5, without it at depth 3 (a known LMR trade-off;
    # matches show LMR is still a large net gain, see docs/RESULTS.md).
    b = Board("2rr3k/pp3pp1/1nnqbN1p/3pN3/2pP4/2P3Q1/PPB4P/R4RK1 w - - 0 1")
    e = engine()
    assert move_to_uci(e.search(b, depth=5)) == "g3g6"
    assert e.last_info["score"] >= MATE - 10
    e = engine(LMR=False)
    assert move_to_uci(e.search(b, depth=3)) == "g3g6"


def test_avoids_being_mated_in_one():
    # Black threatens Rd1#; whatever White plays, Black must not have a mate in one.
    e = engine()
    b = Board("3r2k1/5ppp/8/8/8/8/5PPP/6K1 w - - 0 1")
    m = e.search(b, depth=3)
    b.make_move(m)
    assert not any(move_to_uci(x) == "d8d1" and _mates(b, x) for x in legal_moves(b))


def _mates(b, move):
    b.make_move(move)
    mated = not legal_moves(b)
    b.unmake_move()
    return mated


def test_no_legal_moves_returns_none():
    assert engine().search(Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"), depth=2) is None


def test_search_leaves_board_unchanged():
    b = Board("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
    fen, h = b.fen(), b.hash
    engine(NullMove=True, LMR=True, PVS=True, Aspiration=True).search(b, depth=4)
    assert b.fen() == fen and b.hash == h and not b.history


@pytest.mark.parametrize("feature", ["NullMove", "LMR", "PVS", "Aspiration", "Killers", "History"])
def test_each_feature_toggle_returns_legal_move(feature):
    b = Board("r1bq1rk1/ppp2ppp/2np1n2/2b1p3/2B1P3/2NP1N2/PPP2PPP/R1BQ1RK1 w - - 0 7")
    for on in (True, False):
        m = engine(**{feature: on}).search(b, depth=3)
        assert m in legal_moves(b)


def test_movetime_is_respected():
    e = engine()
    b = Board("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
    t = time.perf_counter()
    m = e.search(b, movetime=500)
    assert m in legal_moves(b)
    assert time.perf_counter() - t < 2.0


def test_clock_time_is_respected():
    e = engine()
    b = Board()
    t = time.perf_counter()
    e.search(b, wtime=3000, btime=3000)
    assert time.perf_counter() - t < 1.5


def test_stop_interrupts_infinite_search():
    e = engine()
    b = Board()
    result = {}
    th = threading.Thread(target=lambda: result.setdefault("m", e.search(b, infinite=True)))
    th.start()
    time.sleep(0.5)
    e.stop()
    th.join(5)
    assert not th.is_alive() and result["m"] in legal_moves(b)


def test_repetition_scores_as_draw_inside_search():
    e = engine()
    b = Board()
    for u in ("g1f3", "g8f6", "f3g1", "f6g8"):
        b.make_move(next(m for m in legal_moves(b) if move_to_uci(m) == u))
    e._start, e._hard, e._node_limit, e._completed = time.perf_counter(), None, None, 1
    e.seldepth = 0
    assert e.alpha_beta(b, 3, -10**6, 10**6, ply=1) == 0


def test_book_move_used_from_start_position():
    e = Engine()
    m = e.search(Board(), depth=3)
    assert e.last_info == {"book": True} and m in legal_moves(Board())


# ── TT ───────────────────────────────────────────────────────────────────────

def test_mate_scores_are_ply_relative_in_tt():
    # "mate in 3 plies from the root", found at ply 2, is mate in 1 ply from that node.
    s = MATE - 3
    assert score_to_tt(s, 2) == MATE - 1
    assert score_from_tt(score_to_tt(s, 2), 2) == s
    assert score_from_tt(score_to_tt(-s, 2), 2) == -s
    assert score_to_tt(150, 7) == 150


def test_tt_replacement_policy():
    tt = TranspositionTable(1)
    k1 = 12345
    k2 = k1 + tt.size            # same slot, different position
    tt.store(k1, 8, 10, EXACT, (1, 2, None), 0)
    tt.store(k2, 3, 20, EXACT, None, 0)
    assert tt.probe(k1) is not None and tt.probe(k2) is None   # deeper entry kept
    tt.new_search()
    tt.store(k2, 3, 20, LOWER, None, 0)
    assert tt.probe(k2) is not None                            # old-search entry replaced
    tt.store(k2, 5, 30, EXACT, None, 0)
    assert tt.probe(k2)[4] is None and tt.probe(k2)[1] == 5


def test_tt_keeps_move_when_storing_without_one():
    tt = TranspositionTable(1)
    tt.store(7, 2, 0, EXACT, (8, 16, None), 0)
    tt.store(7, 3, 0, LOWER, None, 0)
    assert tt.probe(7)[4] == (8, 16, None)


def test_score_formatting():
    assert format_score(35) == "+0.35"
    assert format_score(MATE - 1) == "M1" and format_score(-(MATE - 2)) == "-M1"
    assert uci_score(MATE - 3) == "mate 2" and uci_score(-120) == "cp -120"
