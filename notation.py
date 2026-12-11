

from board import EMPTY, PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING, WHITE, BLACK, Board
from movegen import legal_moves, is_in_check, is_checkmate

PIECE_LETTER = {'N': KNIGHT, 'B': BISHOP, 'R': ROOK, 'Q': QUEEN, 'K': KING}
PROMO_LETTER = {'q': QUEEN,  'r': ROOK,   'b': BISHOP, 'n': KNIGHT}
PROMO_CHAR   = {v: k for k, v in PROMO_LETTER.items()}


def move_to_uci(move) -> str:
    """(from, to, promo) -> 'e2e4' / 'e7e8q' (UCI long algebraic)."""
    from_sq, to_sq, promo = move
    s = Board.name(from_sq) + Board.name(to_sq)
    return s + PROMO_CHAR[promo] if promo else s


def uci_to_move(text: str, board: Board):
    """'e2e4' / 'e7e8q' -> the matching legal move, or None."""
    text = text.strip().lower()
    if len(text) not in (4, 5):
        return None
    try:
        from_sq = Board.from_name(text[0:2])
        to_sq = Board.from_name(text[2:4])
    except ValueError:
        return None
    promo = PROMO_LETTER.get(text[4]) if len(text) == 5 else None
    move = (from_sq, to_sq, promo)
    return move if move in legal_moves(board) else None


def parse_move(notation: str, board: Board):
    """
    Parse a move from the user. Accepts:
      - Long algebraic:  e2e4, e7e8q
      - Standard algebraic: e4, Nf3, Bxc4, O-O, O-O-O, exd5, Rd1=Q
    Returns (from_sq, to_sq, promo) or None if invalid/illegal.
    """
    notation = notation.strip().replace('x', '').replace('+', '').replace('#', '').replace('=', '')
    moves = legal_moves(board)

    # ── Castling ─────────────────────────────────────────────────────────────
    if notation in ('O-O', 'OO', '0-0', '00'):
        king_sq = 60 if board.turn == WHITE else 4
        target  = king_sq + 2
        for m in moves:
            if m[0] == king_sq and m[1] == target:
                return m
        return None
    if notation in ('O-O-O', 'OOO', '0-0-0', '000'):
        king_sq = 60 if board.turn == WHITE else 4
        target  = king_sq - 2
        for m in moves:
            if m[0] == king_sq and m[1] == target:
                return m
        return None

    # ── Long algebraic: e2e4 or e7e8q ────────────────────────────────────────
    if len(notation) in (4, 5) and notation[0] in 'abcdefgh' and notation[2] in 'abcdefgh':
        try:
            from_sq = Board.from_name(notation[0:2])
            to_sq   = Board.from_name(notation[2:4])
            promo   = PROMO_LETTER.get(notation[4].lower()) if len(notation) == 5 else None
            move = (from_sq, to_sq, promo)
            if move in moves:
                return move
            # Try with queen promotion if no promo specified but pawn reaches back rank
            if promo is None:
                move_q = (from_sq, to_sq, QUEEN)
                if move_q in moves:
                    return move_q
        except (ValueError, IndexError):
            pass
        return None

    # ── Standard algebraic ────────────────────────────────────────────────────
    try:
        promo = None
        if notation and notation[-1].lower() in PROMO_LETTER:
            promo = PROMO_LETTER[notation[-1].lower()]
            notation = notation[:-1]

        # Destination square is always last two chars
        dest_str = notation[-2:]
        to_sq = Board.from_name(dest_str)

        # Piece type
        if notation and notation[0].isupper():
            ptype = PIECE_LETTER.get(notation[0], PAWN)
            hint  = notation[1:-2]  # disambiguator (file/rank)
        else:
            ptype = PAWN
            hint  = notation[:-2]

        candidates = []
        for m in moves:
            from_sq_, to_sq_, promo_ = m
            if to_sq_ != to_sq:
                continue
            piece = board.squares[from_sq_]
            if piece == EMPTY or piece[1] != ptype:
                continue
            if promo is not None and promo_ != promo:
                continue
            if hint:
                sq_name = Board.name(from_sq_)
                if hint not in sq_name:
                    continue
            candidates.append(m)

        if len(candidates) == 1:
            return candidates[0]
        if len(candidates) > 1:
            print(f"  Ambiguous move '{notation}', please specify (e.g. Raa1).")
        return None

    except Exception:
        return None


def format_move(board_before: Board, move, board_after: Board) -> str:
    """
    Format a move in standard algebraic notation.
    board_before: state BEFORE the move
    board_after:  state AFTER the move
    """
    from_sq, to_sq, promo = move
    piece = board_before.squares[from_sq]
    if piece == EMPTY:
        return "???"
    color, ptype = piece

    piece_letters = {KNIGHT:'N', BISHOP:'B', ROOK:'R', QUEEN:'Q', KING:'K'}

    # Castling
    if ptype == KING:
        if to_sq - from_sq == 2:
            return "O-O"
        if from_sq - to_sq == 2:
            return "O-O-O"

    dest = Board.name(to_sq)
    capture = board_before.squares[to_sq] != EMPTY or to_sq == board_before.en_passant

    if ptype == PAWN:
        if capture:
            notation = Board.name(from_sq)[0] + 'x' + dest
        else:
            notation = dest
        if promo:
            notation += '=' + piece_letters[promo]
    else:
        pl = piece_letters[ptype]
        # Disambiguation
        from movegen import legal_moves as lm
        ambiguous = [
            m for m in lm(board_before, color)
            if m[1] == to_sq
            and board_before.squares[m[0]] == piece
            and m[0] != from_sq
        ]
        disambig = ''
        if ambiguous:
            from_name = Board.name(from_sq)
            files = [Board.name(m[0])[0] for m in ambiguous]
            ranks = [Board.name(m[0])[1] for m in ambiguous]
            if from_name[0] not in files:
                disambig = from_name[0]
            elif from_name[1] not in ranks:
                disambig = from_name[1]
            else:
                disambig = from_name

        notation = pl + disambig + ('x' if capture else '') + dest

    # Check / checkmate suffix
    opp = -color
    if is_checkmate(board_after, opp):
        notation += '#'
    elif is_in_check(board_after, opp):
        notation += '+'

    return notation
