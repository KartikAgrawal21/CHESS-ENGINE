import random

from board import Board, EMPTY, PAWN, QUEEN
from movegen import generate_moves, legal_moves, pinned_pieces, is_square_attacked


def _expected_noisy(board, moves):
    out = set()
    for m in moves:
        frm, to, promo = m
        is_ep = board.squares[frm][1] == PAWN and to == board.en_passant
        if board.squares[to] != EMPTY or is_ep:
            if promo in (None, QUEEN):
                out.add(m)
        elif promo == QUEEN:
            out.add(m)
    return out


def test_captures_only_matches_filtered_full_generation():
    rng = random.Random(5)
    for fen in ["r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
                "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8"]:
        b = Board(fen)
        for _ in range(80):
            full = generate_moves(b, b.turn)
            noisy = set(generate_moves(b, b.turn, captures_only=True))
            assert noisy == _expected_noisy(b, full), b.fen()
            moves = legal_moves(b)
            if not moves:
                break
            b.make_move(rng.choice(moves))


def test_pin_detection():
    # Knight e2 is pinned by the rook on e8; bishop c3 by the queen on a5 (a5-e1 diagonal).
    b = Board("4r1k1/8/8/q7/8/2B5/4N3/4K3 w - - 0 1")
    assert pinned_pieces(b, b.turn) == {Board.from_name("e2"), Board.from_name("c3")}
    # pinned knight has no legal moves
    assert not [m for m in legal_moves(b) if m[0] == Board.from_name("e2")]


def test_en_passant_discovered_check_is_illegal():
    # Taking en passant would expose the white king on a5 to the rook on h5.
    b = Board("8/8/8/KPp4r/8/8/8/7k w - c6 0 1")
    assert (Board.from_name("b5"), Board.from_name("c6"), None) not in legal_moves(b)


def test_is_square_attacked_basics():
    b = Board("4k3/8/8/8/8/8/3p4/4K3 w - - 0 1")
    assert is_square_attacked(b, Board.from_name("e1"), -b.turn)    # pawn d2 hits e1
    assert not is_square_attacked(b, Board.from_name("d1"), -b.turn)
