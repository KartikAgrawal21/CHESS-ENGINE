# Perft against published node counts (https://www.chessprogramming.org/Perft_Results).
import pytest

from board import Board
from perft import perft, divide

POSITIONS = {
    "startpos": ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1",
                 [20, 400, 8902, 197281]),
    "kiwipete": ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
                 [48, 2039, 97862, 4085603]),
    "pos3":     ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - - 0 1",
                 [14, 191, 2812, 43238, 674624]),
    "pos4":     ("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq - 0 1",
                 [6, 264, 9467, 422333]),
    "pos4_mirror": ("r2q1rk1/pP1p2pp/Q4n2/bbp1p3/Np6/1B3NBn/pPPP1PPP/R3K2R b KQ - 0 1",
                    [6, 264, 9467, 422333]),
    "pos5":     ("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ - 1 8",
                 [44, 1486, 62379, 2103487]),
    "pos6":     ("r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - - 0 10",
                 [46, 2079, 89890]),
}

# Fast cases: total node count kept small so the default run stays quick.
FAST = [(name, d) for name, (_, counts) in POSITIONS.items()
        for d in range(1, len(counts) + 1) if counts[d - 1] <= 100_000]
SLOW = [(name, d) for name, (_, counts) in POSITIONS.items()
        for d in range(1, len(counts) + 1) if counts[d - 1] > 100_000]


@pytest.mark.parametrize("name,depth", FAST)
def test_perft_fast(name, depth):
    fen, counts = POSITIONS[name]
    assert perft(Board(fen), depth) == counts[depth - 1]


@pytest.mark.slow
@pytest.mark.parametrize("name,depth", SLOW)
def test_perft_slow(name, depth):
    fen, counts = POSITIONS[name]
    assert perft(Board(fen), depth) == counts[depth - 1]


def test_divide_sums_to_perft():
    board = Board(POSITIONS["kiwipete"][0])
    d = divide(board, 2)
    assert len(d) == 48
    assert sum(d.values()) == 2039


def test_perft_leaves_board_unchanged():
    board = Board(POSITIONS["kiwipete"][0])
    fen, h = board.fen(), board.hash
    perft(board, 3)
    assert board.fen() == fen and board.hash == h
