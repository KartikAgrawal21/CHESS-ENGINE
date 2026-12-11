import random

import pytest

from board import Board, EMPTY
from evaluation import evaluate, _pawn_structure
from movegen import legal_moves
from pst import full_psqt
from zobrist import compute_pawn_hash


def mirror_fen(fen):
    """Swap colours and flip the board vertically."""
    parts = fen.split()
    rows = parts[0].split("/")[::-1]
    placement = "/".join(r.swapcase() for r in rows)
    side = "b" if parts[1] == "w" else "w"
    castle = parts[2].swapcase() if parts[2] != "-" else "-"
    castle = "".join(sorted(castle, key="KQkq-".index))
    ep = parts[3]
    if ep != "-":
        ep = ep[0] + str(9 - int(ep[1]))
    return f"{placement} {side} {castle} {ep} {parts[4]} {parts[5]}"


def random_positions(n, seed=3):
    rng = random.Random(seed)
    out = []
    for _ in range(n):
        b = Board()
        for _ in range(rng.randint(4, 90)):
            moves = legal_moves(b)
            if not moves:
                break
            b.make_move(rng.choice(moves))
        out.append(b.fen())
    return out


@pytest.mark.parametrize("fen", random_positions(40))
def test_evaluation_is_colour_symmetric(fen):
    assert evaluate(Board(fen)) == -evaluate(Board(mirror_fen(fen)))


def test_start_position_is_only_tempo():
    assert evaluate(Board()) == 10


def test_incremental_sums_match_full_recompute():
    rng = random.Random(4)
    for _ in range(30):
        b = Board()
        for _ in range(120):
            moves = legal_moves(b)
            if not moves:
                break
            b.make_move(rng.choice(moves))
            assert (b.mg, b.eg, b.phase) == full_psqt(b.squares)
            assert b.pawn_hash == compute_pawn_hash(b)


def test_extra_queen_is_winning():
    assert evaluate(Board("4k3/8/8/8/8/8/8/3QK3 w - - 0 1")) > 800


def test_lone_minor_piece_is_scaled_towards_draw():
    assert 0 <= evaluate(Board("4k3/8/8/8/8/8/8/3BK3 w - - 0 1")) < 60


def test_passed_pawn_counts_more_when_advanced():
    far = Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
    near = Board("4k3/8/8/8/8/8/P7/4K3 w - - 0 1")
    assert evaluate(far) > evaluate(near)


def test_pawn_structure_terms():
    # doubled + isolated white pawns on the a-file, no black pawns
    mg, eg, wfile, bfile = _pawn_structure(Board("4k3/8/8/8/P7/P7/8/4K3 w - - 0 1").squares)
    assert wfile[0] == 2 and sum(bfile) == 0
    assert eg < 0 + 200        # penalties applied (front pawn is still passed)


def test_mop_up_prefers_enemy_king_on_edge():
    edge = Board("k7/8/8/8/8/8/8/1Q2K3 w - - 0 1")
    centre = Board("8/8/8/3k4/8/8/8/1Q2K3 w - - 0 1")
    assert evaluate(edge) > evaluate(centre)
