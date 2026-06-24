# =============================================================================
# zobrist.py — Zobrist hashing for fast, incremental position fingerprinting
# =============================================================================
#
# Instead of hashing the whole board string (slow), we XOR random 64-bit
# numbers for each piece/square combination. Updating after a move is O(1):
# just XOR out the old piece and XOR in the new one.
#
# Key space:
#   pieces     : 12 piece types × 64 squares
#   side       : 1 number (XOR when it's Black's turn)
#   castling   : 4 numbers (one per right)
#   en passant : 8 numbers (one per file)
# =============================================================================

import random

_rng = random.Random(20250101)   # fixed seed → reproducible keys

def _rand():
    return _rng.getrandbits(64)

# ── Tables ───────────────────────────────────────────────────────────────────

from board import PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING, WHITE, BLACK

# Map (color, piece_type) → index 0–11
_PIECE_INDEX = {
    (WHITE, PAWN):   0, (WHITE, KNIGHT): 1, (WHITE, BISHOP): 2,
    (WHITE, ROOK):   3, (WHITE, QUEEN):  4, (WHITE, KING):   5,
    (BLACK, PAWN):   6, (BLACK, KNIGHT): 7, (BLACK, BISHOP): 8,
    (BLACK, ROOK):   9, (BLACK, QUEEN): 10, (BLACK, KING):  11,
}

# PIECE_SQ[piece_idx][square] = random 64-bit int
PIECE_SQ  = [[_rand() for _ in range(64)] for _ in range(12)]

SIDE_KEY  = _rand()   # XOR this when it is Black's turn

# Castling: K, Q, k, q
CASTLE_KEYS = {
    'K': _rand(), 'Q': _rand(),
    'k': _rand(), 'q': _rand(),
}

# En passant: index by file (0=a … 7=h)
EP_KEYS = [_rand() for _ in range(8)]


# ── Helper functions ──────────────────────────────────────────────────────────

def piece_key(piece, sq: int) -> int:
    """XOR contribution of one piece on one square."""
    return PIECE_SQ[_PIECE_INDEX[piece]][sq]


def compute_hash(board) -> int:
    """
    Compute the full Zobrist hash from scratch.
    Use this once at the start; then update incrementally.
    """
    h = 0
    for sq, piece in enumerate(board.squares):
        if piece != 0:   # EMPTY == 0
            h ^= PIECE_SQ[_PIECE_INDEX[piece]][sq]
    if board.turn == BLACK:
        h ^= SIDE_KEY
    for right, active in board.castling.items():
        if active:
            h ^= CASTLE_KEYS[right]
    if board.en_passant is not None:
        file = board.en_passant % 8
        h ^= EP_KEYS[file]
    return h
