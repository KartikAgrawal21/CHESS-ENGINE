# =============================================================================
# evaluation.py — static evaluation (score from White's point of view)
# =============================================================================
# Moved out of engine.py unchanged in milestone 1; rewritten in milestone 4.

from board import (
    EMPTY, PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING,
    WHITE, BLACK, PIECE_VALUES,
)
from movegen import pseudo_legal_moves

PST = {
    PAWN: [
         0,  0,  0,  0,  0,  0,  0,  0,
        50, 50, 50, 50, 50, 50, 50, 50,
        10, 10, 20, 30, 30, 20, 10, 10,
         5,  5, 10, 25, 25, 10,  5,  5,
         0,  0,  0, 20, 20,  0,  0,  0,
         5, -5,-10,  0,  0,-10, -5,  5,
         5, 10, 10,-20,-20, 10, 10,  5,
         0,  0,  0,  0,  0,  0,  0,  0,
    ],
    KNIGHT: [
        -50,-40,-30,-30,-30,-30,-40,-50,
        -40,-20,  0,  0,  0,  0,-20,-40,
        -30,  0, 10, 15, 15, 10,  0,-30,
        -30,  5, 15, 20, 20, 15,  5,-30,
        -30,  0, 15, 20, 20, 15,  0,-30,
        -30,  5, 10, 15, 15, 10,  5,-30,
        -40,-20,  0,  5,  5,  0,-20,-40,
        -50,-40,-30,-30,-30,-30,-40,-50,
    ],
    BISHOP: [
        -20,-10,-10,-10,-10,-10,-10,-20,
        -10,  0,  0,  0,  0,  0,  0,-10,
        -10,  0,  5, 10, 10,  5,  0,-10,
        -10,  5,  5, 10, 10,  5,  5,-10,
        -10,  0, 10, 10, 10, 10,  0,-10,
        -10, 10, 10, 10, 10, 10, 10,-10,
        -10,  5,  0,  0,  0,  0,  5,-10,
        -20,-10,-10,-10,-10,-10,-10,-20,
    ],
    ROOK: [
         0,  0,  0,  0,  0,  0,  0,  0,
         5, 10, 10, 10, 10, 10, 10,  5,
        -5,  0,  0,  0,  0,  0,  0, -5,
        -5,  0,  0,  0,  0,  0,  0, -5,
        -5,  0,  0,  0,  0,  0,  0, -5,
        -5,  0,  0,  0,  0,  0,  0, -5,
        -5,  0,  0,  0,  0,  0,  0, -5,
         0,  0,  0,  5,  5,  0,  0,  0,
    ],
    QUEEN: [
        -20,-10,-10, -5, -5,-10,-10,-20,
        -10,  0,  0,  0,  0,  0,  0,-10,
        -10,  0,  5,  5,  5,  5,  0,-10,
         -5,  0,  5,  5,  5,  5,  0, -5,
          0,  0,  5,  5,  5,  5,  0, -5,
        -10,  5,  5,  5,  5,  5,  0,-10,
        -10,  0,  5,  0,  0,  0,  0,-10,
        -20,-10,-10, -5, -5,-10,-10,-20,
    ],
    KING: [
        -30,-40,-40,-50,-50,-40,-40,-30,
        -30,-40,-40,-50,-50,-40,-40,-30,
        -30,-40,-40,-50,-50,-40,-40,-30,
        -30,-40,-40,-50,-50,-40,-40,-30,
        -20,-30,-30,-40,-40,-30,-30,-20,
        -10,-20,-20,-20,-20,-20,-20,-10,
         20, 20,  0,  0,  0,  0, 20, 20,
         20, 30, 10,  0,  0, 10, 30, 20,
    ],
}


def _is_endgame(board):
    queens = sum(1 for p in board.squares if p != EMPTY and p[1] == QUEEN)
    majors = sum(1 for p in board.squares if p != EMPTY and p[1] in (ROOK, QUEEN))
    minors = sum(1 for p in board.squares if p != EMPTY and p[1] in (KNIGHT, BISHOP))
    return queens == 0 or (queens <= 2 and majors <= 2 and minors <= 2)

KING_ENDGAME_PST = [
    -50,-40,-30,-20,-20,-30,-40,-50,
    -30,-20,-10,  0,  0,-10,-20,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 30, 40, 40, 30,-10,-30,
    -30,-10, 20, 30, 30, 20,-10,-30,
    -30,-30,  0,  0,  0,  0,-30,-30,
    -50,-30,-30,-30,-30,-30,-30,-50,
]


def _king_safety(board, color):
    king_sq = board.find_king(color)
    if king_sq is None:
        return 0
    row, col = divmod(king_sq, 8)
    score    = 0
    pawn_dir = -1 if color == WHITE else 1

    # Pawn shield
    for sc in range(max(0, col - 1), min(8, col + 2)):
        found = False
        for sr in [row + pawn_dir, row + 2 * pawn_dir]:
            if 0 <= sr < 8 and board.squares[sr * 8 + sc] == (color, PAWN):
                found = True
                break
        if not found:
            score -= 10

    # Open files near king
    for fc in range(max(0, col - 1), min(8, col + 2)):
        own_pawn   = any(board.squares[r*8+fc] == (color, PAWN) for r in range(8))
        enemy_pawn = any(board.squares[r*8+fc] == (-color, PAWN) for r in range(8))
        if not own_pawn:
            score -= 15 if not enemy_pawn else 8

    return score


def _passed_pawn_bonus(board, color):
    score = 0
    rank_bonus = [0, 10, 20, 35, 55, 80, 110, 0]
    enemy = -color
    for sq, piece in enumerate(board.squares):
        if piece == EMPTY or piece != (color, PAWN):
            continue
        row, col = divmod(sq, 8)
        if color == WHITE:
            front_rows = range(0, row)
            rank_idx   = 7 - row
        else:
            front_rows = range(row + 1, 8)
            rank_idx   = row
        blocked = any(
            board.squares[fr * 8 + fc] != EMPTY
            and board.squares[fr * 8 + fc][0] == enemy
            and board.squares[fr * 8 + fc][1] == PAWN
            for fr in front_rows
            for fc in range(max(0, col - 1), min(8, col + 2))
        )
        if not blocked:
            score += rank_bonus[rank_idx]
    return score


def _pawn_structure(board, color):
    score = 0
    files = [[] for _ in range(8)]
    for sq, piece in enumerate(board.squares):
        if piece != EMPTY and piece == (color, PAWN):
            files[sq % 8].append(sq // 8)
    for f, rows in enumerate(files):
        if len(rows) > 1:
            score -= 15 * (len(rows) - 1)
        if rows:
            neighbours = (files[f-1] if f > 0 else []) + (files[f+1] if f < 7 else [])
            if not neighbours:
                score -= 15
    return score


def _mobility(board, color):
    return sum(1 for _ in pseudo_legal_moves(board, color))




def evaluate(board):
    endgame = _is_endgame(board)
    score   = 0

    for sq, piece in enumerate(board.squares):
        if piece == EMPTY:
            continue
        color, ptype = piece
        value = PIECE_VALUES[ptype]

        if ptype == KING and endgame:
            pst_table = KING_ENDGAME_PST
        else:
            pst_table = PST[ptype]

        pst_idx   = sq if color == WHITE else (7 - sq // 8) * 8 + sq % 8
        pst_bonus = pst_table[pst_idx]
        sign      = 1 if color == WHITE else -1
        score    += sign * (value + pst_bonus)

    if not endgame:
        score += _king_safety(board, WHITE)
        score -= _king_safety(board, BLACK)

    score += _passed_pawn_bonus(board, WHITE)
    score -= _passed_pawn_bonus(board, BLACK)
    score += _pawn_structure(board, WHITE)
    score -= _pawn_structure(board, BLACK)
    score += _mobility(board, WHITE) * 2
    score -= _mobility(board, BLACK) * 2

    return score
