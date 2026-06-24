

from board import (
    EMPTY, PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING,
    WHITE, BLACK, Board
)

KNIGHT_MOVES = [(-2,-1),(-2,1),(-1,-2),(-1,2),(1,-2),(1,2),(2,-1),(2,1)]
BISHOP_DIRS  = [(-1,-1),(-1,1),(1,-1),(1,1)]
ROOK_DIRS    = [(-1,0),(1,0),(0,-1),(0,1)]
QUEEN_DIRS   = BISHOP_DIRS + ROOK_DIRS
KING_DIRS    = QUEEN_DIRS


def on_board(r, c):
    return 0 <= r < 8 and 0 <= c < 8


def pseudo_legal_moves(board: Board, color: int):
    """
    Generate all pseudo-legal moves for `color` (does not filter checks).
    Yields (from_sq, to_sq, promotion or None)
    """
    for from_sq, piece in enumerate(board.squares):
        if piece == EMPTY or piece[0] != color:
            continue
        _, ptype = piece
        r, c = divmod(from_sq, 8)

        if ptype == PAWN:
            yield from _pawn_moves(board, from_sq, r, c, color)
        elif ptype == KNIGHT:
            yield from _knight_moves(board, from_sq, r, c, color)
        elif ptype == BISHOP:
            yield from _slider_moves(board, from_sq, r, c, color, BISHOP_DIRS)
        elif ptype == ROOK:
            yield from _slider_moves(board, from_sq, r, c, color, ROOK_DIRS)
        elif ptype == QUEEN:
            yield from _slider_moves(board, from_sq, r, c, color, QUEEN_DIRS)
        elif ptype == KING:
            yield from _king_moves(board, from_sq, r, c, color)


def _pawn_moves(board, from_sq, r, c, color):
    direction = -1 if color == WHITE else 1
    start_row  =  6 if color == WHITE else 1
    promo_row  =  0 if color == WHITE else 7

    # Single push
    nr = r + direction
    if on_board(nr, c) and board.squares[nr*8+c] == EMPTY:
        if nr == promo_row:
            for p in (QUEEN, ROOK, BISHOP, KNIGHT):
                yield (from_sq, nr*8+c, p)
        else:
            yield (from_sq, nr*8+c, None)
            # Double push from starting rank
            if r == start_row:
                nr2 = r + 2*direction
                if board.squares[nr2*8+c] == EMPTY:
                    yield (from_sq, nr2*8+c, None)

    # Captures (diagonal)
    for dc in (-1, 1):
        nc = c + dc
        if not on_board(nr, nc):
            continue
        target_sq = nr*8+nc
        target = board.squares[target_sq]
        is_ep = (target_sq == board.en_passant)
        if (target != EMPTY and target[0] != color) or is_ep:
            if nr == promo_row:
                for p in (QUEEN, ROOK, BISHOP, KNIGHT):
                    yield (from_sq, target_sq, p)
            else:
                yield (from_sq, target_sq, None)


def _knight_moves(board, from_sq, r, c, color):
    for dr, dc in KNIGHT_MOVES:
        nr, nc = r+dr, c+dc
        if not on_board(nr, nc):
            continue
        target = board.squares[nr*8+nc]
        if target == EMPTY or target[0] != color:
            yield (from_sq, nr*8+nc, None)


def _slider_moves(board, from_sq, r, c, color, directions):
    for dr, dc in directions:
        nr, nc = r+dr, c+dc
        while on_board(nr, nc):
            target = board.squares[nr*8+nc]
            if target == EMPTY:
                yield (from_sq, nr*8+nc, None)
            else:
                if target[0] != color:
                    yield (from_sq, nr*8+nc, None)  # capture
                break  # blocked
            nr += dr
            nc += dc


def _king_moves(board, from_sq, r, c, color):
    for dr, dc in KING_DIRS:
        nr, nc = r+dr, c+dc
        if not on_board(nr, nc):
            continue
        target = board.squares[nr*8+nc]
        if target == EMPTY or target[0] != color:
            yield (from_sq, nr*8+nc, None)

    # Castling
    if color == WHITE and from_sq == 60:
        # Kingside
        if (board.castling['K']
                and board.squares[61] == EMPTY
                and board.squares[62] == EMPTY
                and not is_square_attacked(board, 60, BLACK)
                and not is_square_attacked(board, 61, BLACK)
                and not is_square_attacked(board, 62, BLACK)):
            yield (60, 62, None)
        # Queenside
        if (board.castling['Q']
                and board.squares[59] == EMPTY
                and board.squares[58] == EMPTY
                and board.squares[57] == EMPTY
                and not is_square_attacked(board, 60, BLACK)
                and not is_square_attacked(board, 59, BLACK)
                and not is_square_attacked(board, 58, BLACK)):
            yield (60, 58, None)

    elif color == BLACK and from_sq == 4:
        # Kingside
        if (board.castling['k']
                and board.squares[5] == EMPTY
                and board.squares[6] == EMPTY
                and not is_square_attacked(board, 4, WHITE)
                and not is_square_attacked(board, 5, WHITE)
                and not is_square_attacked(board, 6, WHITE)):
            yield (4, 6, None)
        # Queenside
        if (board.castling['q']
                and board.squares[3] == EMPTY
                and board.squares[2] == EMPTY
                and board.squares[1] == EMPTY
                and not is_square_attacked(board, 4, WHITE)
                and not is_square_attacked(board, 3, WHITE)
                and not is_square_attacked(board, 2, WHITE)):
            yield (4, 2, None)


def is_square_attacked(board: Board, sq: int, by_color: int) -> bool:
    """Return True if `sq` is attacked by any piece of `by_color`."""
    r, c = divmod(sq, 8)

    # Knight attacks
    for dr, dc in KNIGHT_MOVES:
        nr, nc = r+dr, c+dc
        if on_board(nr, nc):
            p = board.squares[nr*8+nc]
            if p != EMPTY and p == (by_color, KNIGHT):
                return True

    # Slider attacks (bishop/queen diagonals)
    for dr, dc in BISHOP_DIRS:
        nr, nc = r+dr, c+dc
        while on_board(nr, nc):
            p = board.squares[nr*8+nc]
            if p != EMPTY:
                if p[0] == by_color and p[1] in (BISHOP, QUEEN):
                    return True
                break
            nr += dr; nc += dc

    # Slider attacks (rook/queen straights)
    for dr, dc in ROOK_DIRS:
        nr, nc = r+dr, c+dc
        while on_board(nr, nc):
            p = board.squares[nr*8+nc]
            if p != EMPTY:
                if p[0] == by_color and p[1] in (ROOK, QUEEN):
                    return True
                break
            nr += dr; nc += dc

    # King attacks
    for dr, dc in KING_DIRS:
        nr, nc = r+dr, c+dc
        if on_board(nr, nc):
            p = board.squares[nr*8+nc]
            if p != EMPTY and p == (by_color, KING):
                return True

    # Pawn attacks
    pawn_dir = 1 if by_color == WHITE else -1  # direction pawns ATTACK from
    for dc in (-1, 1):
        nr, nc = r+pawn_dir, c+dc
        if on_board(nr, nc):
            p = board.squares[nr*8+nc]
            if p != EMPTY and p == (by_color, PAWN):
                return True

    return False


def is_in_check(board: Board, color: int) -> bool:
    king_sq = board.find_king(color)
    if king_sq is None:
        return True  # shouldn't happen in legal play
    return is_square_attacked(board, king_sq, -color)


def legal_moves(board: Board, color: int = None):
    """
    Return a list of all fully legal moves for `color` (defaults to board.turn).
    Filters out moves that leave own king in check.
    """
    if color is None:
        color = board.turn
    result = []
    for move in pseudo_legal_moves(board, color):
        board.make_move(move)
        if not is_in_check(board, color):
            result.append(move)
        board.unmake_move()
    return result


def is_checkmate(board: Board, color: int = None) -> bool:
    if color is None:
        color = board.turn
    return is_in_check(board, color) and len(legal_moves(board, color)) == 0


def is_stalemate(board: Board, color: int = None) -> bool:
    if color is None:
        color = board.turn
    return not is_in_check(board, color) and len(legal_moves(board, color)) == 0
