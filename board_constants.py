# =============================================================================
# board_constants.py — shared constants (no imports, so no import cycles)
# =============================================================================
# board.py re-exports everything here, so `from board import PAWN` still works.

EMPTY = 0
PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING = 1, 2, 3, 4, 5, 6

WHITE, BLACK = 1, -1

PIECE_SYMBOLS = {
    (WHITE, PAWN): 'P', (WHITE, KNIGHT): 'N', (WHITE, BISHOP): 'B',
    (WHITE, ROOK): 'R', (WHITE, QUEEN): 'Q', (WHITE, KING): 'K',
    (BLACK, PAWN): 'p', (BLACK, KNIGHT): 'n', (BLACK, BISHOP): 'b',
    (BLACK, ROOK): 'r', (BLACK, QUEEN): 'q', (BLACK, KING): 'k',
}
SYMBOL_TO_PIECE = {v: k for k, v in PIECE_SYMBOLS.items()}

# Castling rights as a 4-bit mask
CASTLE_WK, CASTLE_WQ, CASTLE_BK, CASTLE_BQ = 1, 2, 4, 8
ALL_CASTLING = 15

# Squares (index 0 = a8, 63 = h1)
A8, E8, H8 = 0, 4, 7
A1, E1, H1 = 56, 60, 63

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
