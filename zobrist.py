# =============================================================================
# zobrist.py — Zobrist hashing keys
# =============================================================================
#
# Every (piece, square) pair gets a random 64-bit number. The hash of a
# position is the XOR of the numbers of everything that is "on":
#
#   pieces     : 12 piece kinds x 64 squares
#   side       : SIDE_KEY is XORed in when it is Black's turn
#   castling   : one key per castling-rights bitmask (16 combinations)
#   en passant : one key per file, only when an en-passant capture is possible
#
# XOR is its own inverse, so a move only XORs out what left a square and XORs
# in what arrived: O(1) per move. Board.make_move does that incrementally;
# compute_hash() below recomputes from scratch and is used to verify it.
# =============================================================================

import random

from board_constants import (
    PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING, WHITE, BLACK,
    CASTLE_WK, CASTLE_WQ, CASTLE_BK, CASTLE_BQ,
)

_rng = random.Random(20250101)   # fixed seed -> reproducible keys


def _rand():
    return _rng.getrandbits(64)


# ZOBRIST[(color, piece_type)][square] -> 64-bit key
ZOBRIST = {}
for _color in (WHITE, BLACK):
    for _ptype in (PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING):
        ZOBRIST[(_color, _ptype)] = [_rand() for _ in range(64)]

SIDE_KEY = _rand()   # XOR this when it is Black's turn

# One base key per right; the key of a rights mask is the XOR of its bits.
_BASE_CASTLE = {CASTLE_WK: _rand(), CASTLE_WQ: _rand(),
                CASTLE_BK: _rand(), CASTLE_BQ: _rand()}
CASTLE_KEYS = []
for _mask in range(16):
    _k = 0
    for _bit, _key in _BASE_CASTLE.items():
        if _mask & _bit:
            _k ^= _key
    CASTLE_KEYS.append(_k)

# En passant: indexed by file (0 = a ... 7 = h)
EP_KEYS = [_rand() for _ in range(8)]


def piece_key(piece, sq):
    """XOR contribution of one piece on one square."""
    return ZOBRIST[piece][sq]


def compute_hash(board):
    """Full Zobrist hash from scratch (slow; used for setup and tests)."""
    h = 0
    for sq, piece in enumerate(board.squares):
        if piece != 0:
            h ^= ZOBRIST[piece][sq]
    if board.turn == BLACK:
        h ^= SIDE_KEY
    h ^= CASTLE_KEYS[board.castling]
    if board.en_passant is not None:
        h ^= EP_KEYS[board.en_passant & 7]
    return h


def compute_pawn_hash(board):
    """Hash of the pawns only (key for the pawn-structure cache)."""
    h = 0
    for sq, piece in enumerate(board.squares):
        if piece != 0 and piece[1] == PAWN:
            h ^= ZOBRIST[piece][sq]
    return h
