import random

import pytest

from board import (Board, START_FEN, EMPTY, WHITE, BLACK, PAWN, QUEEN, KNIGHT,
                   KING, ROOK, CASTLE_WK, CASTLE_WQ, CASTLE_BK, CASTLE_BQ)
from movegen import legal_moves, is_checkmate, is_stalemate, is_in_check
from notation import uci_to_move
from zobrist import compute_hash


def play(board, *ucis):
    for u in ucis:
        m = uci_to_move(u, board)
        assert m is not None, f"{u} illegal in {board.fen()}"
        board.make_move(m)


# ── FEN ──────────────────────────────────────────────────────────────────────

@pytest.mark.parametrize("fen", [
    START_FEN,
    "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    "8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
    "rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
])
def test_fen_round_trip(fen):
    assert Board(fen).fen() == fen


@pytest.mark.parametrize("bad", ["", "8/8/8 w - -", "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNX w KQkq - 0 1",
                                 "8/8/8/8/8/8/8/8 w - - 0 1"])
def test_bad_fen_rejected(bad):
    with pytest.raises(ValueError):
        Board(bad)


# ── Hashing ──────────────────────────────────────────────────────────────────

def test_incremental_hash_matches_full_hash_in_random_games():
    rng = random.Random(1)
    for _ in range(60):
        b = Board()
        for _ in range(150):
            moves = legal_moves(b)
            if not moves:
                break
            b.make_move(rng.choice(moves))
            assert b.hash == compute_hash(b), b.fen()


def test_hash_promotion_and_en_passant():
    # promotion with capture, and en passant: the cases the old engine got wrong
    b = Board("1n2k3/P7/8/3pP3/8/8/8/4K3 w - d6 0 1")
    for u in ("a7b8q", "e5d6"):
        bb = b.copy()
        play(bb, u)
        assert bb.hash == compute_hash(bb)


def test_transposition_gives_same_hash():
    a, b = Board(), Board()
    play(a, "g1f3", "g8f6", "b1c3")
    play(b, "b1c3", "g8f6", "g1f3")
    assert a.hash == b.hash


def test_ep_square_only_when_capture_possible():
    b = Board()
    play(b, "e2e4")
    assert b.en_passant is None          # no black pawn can take on e3
    b = Board("4k3/8/8/8/3p4/8/4P3/4K3 w - - 0 1")
    play(b, "e2e4")
    assert b.en_passant == Board.from_name("e3")


def test_make_unmake_restores_everything():
    rng = random.Random(2)
    b = Board()
    for _ in range(300):
        moves = legal_moves(b)
        if not moves:
            break
        snap = (b.fen(), b.hash, dict(b.king_sq), len(b.hash_history))
        m = rng.choice(moves)
        b.make_move(m)
        b.unmake_move()
        assert (b.fen(), b.hash, dict(b.king_sq), len(b.hash_history)) == snap
        b.make_move(m)


def test_null_move_round_trip():
    b = Board("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1")
    fen, h = b.fen(), b.hash
    b.make_null()
    assert b.turn == BLACK and b.hash == compute_hash(b)
    b.unmake_null()
    assert b.fen() == fen and b.hash == h


# ── Special moves ────────────────────────────────────────────────────────────

def test_castling_moves_rook_and_clears_rights():
    b = Board("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1")
    play(b, "e1g1")
    assert b.squares[Board.from_name("f1")] == (WHITE, ROOK)
    assert b.squares[Board.from_name("h1")] == EMPTY
    assert not b.castling & (CASTLE_WK | CASTLE_WQ)
    play(b, "a8a7")
    assert not b.castling & CASTLE_BQ and b.castling & CASTLE_BK


def test_cannot_castle_through_check():
    b = Board("4k3/8/8/8/8/8/5r2/R3K2R w KQ - 0 1")   # rook on f2 hits f1
    ucis = {m for m in map(lambda m: (m[0], m[1]), legal_moves(b))}
    assert (Board.from_name("e1"), Board.from_name("g1")) not in ucis
    assert (Board.from_name("e1"), Board.from_name("c1")) in ucis


def test_capturing_rook_removes_castling_right():
    b = Board("r3k2r/8/8/8/8/8/6B1/R3K2R w KQkq - 0 1")
    play(b, "g2a8")
    assert not b.castling & CASTLE_BQ


def test_en_passant_capture_removes_pawn():
    b = Board("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1")
    play(b, "e5d6")
    assert b.squares[Board.from_name("d5")] == EMPTY
    assert b.squares[Board.from_name("d6")] == (WHITE, PAWN)


def test_all_four_promotions_generated():
    b = Board("4k3/P7/8/8/8/8/8/4K3 w - - 0 1")
    promos = sorted(m[2] for m in legal_moves(b) if m[0] == Board.from_name("a7"))
    assert len(promos) == 4 and QUEEN in promos and KNIGHT in promos


# ── Game end ─────────────────────────────────────────────────────────────────

def test_checkmate_fools_mate():
    b = Board()
    play(b, "f2f3", "e7e5", "g2g4", "d8h4")
    assert is_checkmate(b) and is_in_check(b, WHITE)


def test_stalemate():
    b = Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
    assert is_stalemate(b) and not is_checkmate(b)


def test_threefold_repetition():
    b = Board()
    play(b, "g1f3", "g8f6", "f3g1", "f6g8")
    assert b.repetition_count() == 1
    play(b, "g1f3", "g8f6", "f3g1", "f6g8")
    assert b.repetition_count() == 2


def test_pawn_move_resets_repetition_window():
    b = Board()
    play(b, "g1f3", "g8f6", "f3g1", "f6g8", "e2e4")
    assert b.repetition_count() == 0


@pytest.mark.parametrize("fen,expected", [
    ("8/8/4k3/8/8/3K4/8/8 w - - 0 1", True),
    ("8/8/4k3/8/8/3KN3/8/8 w - - 0 1", True),
    ("8/8/4kb2/8/8/3KB3/8/8 w - - 0 1", True),    # f6 and e3: both dark squares
    ("8/8/4k1b1/8/8/3KB3/8/8 w - - 0 1", False),  # g6 light, e3 dark
    ("8/8/4k3/8/8/3KP3/8/8 w - - 0 1", False),
    ("8/8/4kn2/8/8/3KN3/8/8 w - - 0 1", False),
])
def test_insufficient_material(fen, expected):
    assert Board(fen).is_insufficient_material() == expected


def test_halfmove_clock():
    b = Board()
    play(b, "g1f3", "g8f6")
    assert b.halfmove == 2
    play(b, "e2e4")
    assert b.halfmove == 0
