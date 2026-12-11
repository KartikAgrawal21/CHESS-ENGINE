# =============================================================================
# movegen.py — move generation, attack detection, legality
# =============================================================================
#
# 1. Precomputed tables (built once at import):
#      KNIGHT_TARGETS[sq], KING_TARGETS[sq]  -> squares a knight/king reaches
#      ROOK_RAYS[sq], BISHOP_RAYS[sq]        -> list of rays, each ordered
#                                               outward from sq
#      PAWN_ATTACKS[color][sq]               -> squares a pawn of color on sq hits
#    They replace the old (row, col) arithmetic + on_board() checks, which were
#    the biggest cost in the profile.
#
# 2. Pseudo-legal generation: piece rules only; may leave the king in check.
#
# 3. Legality filter. A pseudo-legal move is illegal only if it leaves our king
#    attacked. When we are NOT in check, that can only happen if
#      - the king itself moves,
#      - a pinned piece moves (it shields the king from a slider), or
#      - en passant (removes two pawns from one rank at once).
#    So only those moves pay for make / is_square_attacked / unmake.
# =============================================================================

from board import (
    EMPTY, PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING,
    WHITE, BLACK, Board, CASTLE_WK, CASTLE_WQ, CASTLE_BK, CASTLE_BQ
)

# ── Precomputed tables ───────────────────────────────────────────────────────

_ORTHO = [(-1, 0), (1, 0), (0, -1), (0, 1)]
_DIAG = [(-1, -1), (-1, 1), (1, -1), (1, 1)]
_KNIGHT = [(-2, -1), (-2, 1), (-1, -2), (-1, 2), (1, -2), (1, 2), (2, -1), (2, 1)]


def _targets(sq, deltas):
    r, c = divmod(sq, 8)
    return [(r + dr) * 8 + (c + dc) for dr, dc in deltas
            if 0 <= r + dr < 8 and 0 <= c + dc < 8]


def _ray(sq, dr, dc):
    r, c = divmod(sq, 8)
    out = []
    r, c = r + dr, c + dc
    while 0 <= r < 8 and 0 <= c < 8:
        out.append(r * 8 + c)
        r, c = r + dr, c + dc
    return out


KNIGHT_TARGETS = [_targets(s, _KNIGHT) for s in range(64)]
KING_TARGETS = [_targets(s, _ORTHO + _DIAG) for s in range(64)]
ROOK_RAYS = [[r for r in (_ray(s, dr, dc) for dr, dc in _ORTHO) if r] for s in range(64)]
BISHOP_RAYS = [[r for r in (_ray(s, dr, dc) for dr, dc in _DIAG) if r] for s in range(64)]
QUEEN_RAYS = [ROOK_RAYS[s] + BISHOP_RAYS[s] for s in range(64)]
# (ray, is_orthogonal) pairs, used by pin detection
_KING_LINES = [[(r, True) for r in ROOK_RAYS[s]] + [(r, False) for r in BISHOP_RAYS[s]]
               for s in range(64)]
PAWN_ATTACKS = {
    WHITE: [_targets(s, [(-1, -1), (-1, 1)]) for s in range(64)],
    BLACK: [_targets(s, [(1, -1), (1, 1)]) for s in range(64)],
}

PROMOS = (QUEEN, ROOK, BISHOP, KNIGHT)

# Kept for code that imported the old direction lists
KNIGHT_MOVES = _KNIGHT
BISHOP_DIRS = _DIAG
ROOK_DIRS = _ORTHO
QUEEN_DIRS = BISHOP_DIRS + ROOK_DIRS
KING_DIRS = QUEEN_DIRS


# ── Pseudo-legal generation ──────────────────────────────────────────────────

def generate_moves(board, color, captures_only=False):
    """
    Pseudo-legal moves for `color` as a list of (from, to, promo).
    captures_only=True gives captures (incl. en passant) and queen
    promotions — the moves quiescence search looks at.
    """
    sq = board.squares
    moves = []
    add = moves.append
    ep = board.en_passant

    for frm in range(64):
        piece = sq[frm]
        if piece == EMPTY or piece[0] != color:
            continue
        ptype = piece[1]

        if ptype == PAWN:
            _pawn_moves(sq, frm, color, ep, captures_only, add)
        elif ptype == KNIGHT:
            for to in KNIGHT_TARGETS[frm]:
                t = sq[to]
                if t == EMPTY:
                    if not captures_only:
                        add((frm, to, None))
                elif t[0] != color:
                    add((frm, to, None))
        elif ptype == KING:
            for to in KING_TARGETS[frm]:
                t = sq[to]
                if t == EMPTY:
                    if not captures_only:
                        add((frm, to, None))
                elif t[0] != color:
                    add((frm, to, None))
            if not captures_only:
                _castling_moves(board, frm, color, add)
        else:
            rays = (BISHOP_RAYS if ptype == BISHOP else
                    ROOK_RAYS if ptype == ROOK else QUEEN_RAYS)[frm]
            for ray in rays:
                for to in ray:
                    t = sq[to]
                    if t == EMPTY:
                        if not captures_only:
                            add((frm, to, None))
                    else:
                        if t[0] != color:
                            add((frm, to, None))
                        break
    return moves


def _pawn_moves(sq, frm, color, ep, captures_only, add):
    if color == WHITE:
        step, start_row, promo_row = -8, 6, 0
    else:
        step, start_row, promo_row = 8, 1, 7
    row = frm >> 3
    to = frm + step
    promotes = (to >> 3) == promo_row

    # Pushes
    if sq[to] == EMPTY:
        if promotes:
            if captures_only:
                add((frm, to, QUEEN))
            else:
                for p in PROMOS:
                    add((frm, to, p))
        elif not captures_only:
            add((frm, to, None))
            if row == start_row and sq[to + step] == EMPTY:
                add((frm, to + step, None))

    # Captures
    for to in PAWN_ATTACKS[color][frm]:
        t = sq[to]
        if (t != EMPTY and t[0] != color) or to == ep:
            if promotes:
                if captures_only:
                    add((frm, to, QUEEN))
                else:
                    for p in PROMOS:
                        add((frm, to, p))
            else:
                add((frm, to, None))


def _castling_moves(board, frm, color, add):
    sq = board.squares
    rights = board.castling
    if color == WHITE:
        if frm != 60 or not rights & (CASTLE_WK | CASTLE_WQ):
            return
        if (rights & CASTLE_WK and sq[61] == EMPTY and sq[62] == EMPTY
                and not is_square_attacked(board, 60, BLACK)
                and not is_square_attacked(board, 61, BLACK)
                and not is_square_attacked(board, 62, BLACK)):
            add((60, 62, None))
        if (rights & CASTLE_WQ and sq[59] == EMPTY and sq[58] == EMPTY
                and sq[57] == EMPTY
                and not is_square_attacked(board, 60, BLACK)
                and not is_square_attacked(board, 59, BLACK)
                and not is_square_attacked(board, 58, BLACK)):
            add((60, 58, None))
    else:
        if frm != 4 or not rights & (CASTLE_BK | CASTLE_BQ):
            return
        if (rights & CASTLE_BK and sq[5] == EMPTY and sq[6] == EMPTY
                and not is_square_attacked(board, 4, WHITE)
                and not is_square_attacked(board, 5, WHITE)
                and not is_square_attacked(board, 6, WHITE)):
            add((4, 6, None))
        if (rights & CASTLE_BQ and sq[3] == EMPTY and sq[2] == EMPTY
                and sq[1] == EMPTY
                and not is_square_attacked(board, 4, WHITE)
                and not is_square_attacked(board, 3, WHITE)
                and not is_square_attacked(board, 2, WHITE)):
            add((4, 2, None))


def pseudo_legal_moves(board: Board, color: int):
    """Backward-compatible name for generate_moves."""
    return generate_moves(board, color)


# ── Attacks ──────────────────────────────────────────────────────────────────

def is_square_attacked(board: Board, target: int, by_color: int) -> bool:
    """True if `target` is attacked by any piece of `by_color`."""
    sq = board.squares

    # A pawn of by_color attacks target from the squares a pawn of the
    # other colour standing on target would attack.
    pawn = (by_color, PAWN)
    for s in PAWN_ATTACKS[-by_color][target]:
        if sq[s] == pawn:
            return True
    knight = (by_color, KNIGHT)
    for s in KNIGHT_TARGETS[target]:
        if sq[s] == knight:
            return True
    for ray in ROOK_RAYS[target]:
        for s in ray:
            p = sq[s]
            if p != EMPTY:
                if p[0] == by_color and (p[1] == ROOK or p[1] == QUEEN):
                    return True
                break
    for ray in BISHOP_RAYS[target]:
        for s in ray:
            p = sq[s]
            if p != EMPTY:
                if p[0] == by_color and (p[1] == BISHOP or p[1] == QUEEN):
                    return True
                break
    king = (by_color, KING)
    for s in KING_TARGETS[target]:
        if sq[s] == king:
            return True
    return False


def is_in_check(board: Board, color: int) -> bool:
    return is_square_attacked(board, board.king_sq[color], -color)


def pinned_pieces(board: Board, color: int) -> set:
    """Squares of `color` pieces pinned against their own king."""
    sq = board.squares
    pinned = set()
    for ray, ortho in _KING_LINES[board.king_sq[color]]:
        own = -1
        for s in ray:
            p = sq[s]
            if p == EMPTY:
                continue
            if p[0] == color:
                if own >= 0:
                    break          # two own pieces: no pin on this ray
                own = s
            else:
                if own >= 0 and (p[1] == QUEEN or
                                 p[1] == (ROOK if ortho else BISHOP)):
                    pinned.add(own)
                break
    return pinned


# ── Legal moves ──────────────────────────────────────────────────────────────

def filter_legal(board: Board, moves, color: int, in_check: bool):
    """Keep the moves of `moves` that do not leave `color`'s king attacked."""
    king = board.king_sq[color]
    pinned = pinned_pieces(board, color)
    ep = board.en_passant
    sq = board.squares
    legal = []
    for m in moves:
        frm = m[0]
        if (not in_check and frm != king and frm not in pinned
                and not (m[1] == ep and sq[frm][1] == PAWN)):
            legal.append(m)
            continue
        board.make_move(m)
        if not is_square_attacked(board, board.king_sq[color], -color):
            legal.append(m)
        board.unmake_move()
    return legal


def legal_moves(board: Board, color: int = None):
    """All fully legal moves for `color` (defaults to the side to move)."""
    if color is None:
        color = board.turn
    in_check = is_in_check(board, color)
    return filter_legal(board, generate_moves(board, color), color, in_check)


def is_checkmate(board: Board, color: int = None) -> bool:
    if color is None:
        color = board.turn
    return is_in_check(board, color) and not legal_moves(board, color)


def is_stalemate(board: Board, color: int = None) -> bool:
    if color is None:
        color = board.turn
    return not is_in_check(board, color) and not legal_moves(board, color)
