

# ── Piece constants ──────────────────────────────────────────────────────────
EMPTY = 0
PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING = 1, 2, 3, 4, 5, 6

WHITE, BLACK = 1, -1

PIECE_SYMBOLS = {
    (WHITE, PAWN): 'P', (WHITE, KNIGHT): 'N', (WHITE, BISHOP): 'B',
    (WHITE, ROOK): 'R', (WHITE, QUEEN): 'Q', (WHITE, KING): 'K',
    (BLACK, PAWN): 'p', (BLACK, KNIGHT): 'n', (BLACK, BISHOP): 'b',
    (BLACK, ROOK): 'r', (BLACK, QUEEN): 'q', (BLACK, KING): 'k',
}

PIECE_VALUES = {
    PAWN: 100, KNIGHT: 320, BISHOP: 330,
    ROOK: 500, QUEEN: 900, KING: 20000
}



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


class Board:
    """
    Represents the full chess game state.

    Attributes:
        squares   : list[64] — (color, piece_type) or EMPTY
        turn      : WHITE or BLACK
        castling  : dict with booleans for each castling right
        en_passant: target square index or None
        halfmove  : halfmove clock (50-move rule)
        fullmove  : fullmove number
        history   : list of (move, captured, ep, castling_snapshot, halfmove)
    """

    def __init__(self):
        self.squares = [EMPTY] * 64
        self.turn = WHITE
        self.castling = {
            'K': True, 'Q': True,   # White kingside / queenside
            'k': True, 'q': True,   # Black kingside / queenside
        }
        self.en_passant = None
        self.halfmove = 0
        self.fullmove = 1
        self.history = []
        self._setup_starting_position()

    

    def _setup_starting_position(self):
        back_rank = [ROOK, KNIGHT, BISHOP, QUEEN, KING, BISHOP, KNIGHT, ROOK]
        for col, piece in enumerate(back_rank):
            self.squares[col]      = (BLACK, piece)   # row 8 (index 0–7)
            self.squares[56 + col] = (WHITE, piece)   # row 1 (index 56–63)
        for col in range(8):
            self.squares[8  + col] = (BLACK, PAWN)    # row 7
            self.squares[48 + col] = (WHITE, PAWN)    # row 2


    @staticmethod
    def sq(row, col):
        """(row 0=rank8, col 0=a) → square index 0–63"""
        return row * 8 + col

    @staticmethod
    def rc(sq):
        """Square index → (row, col)"""
        return divmod(sq, 8)

    @staticmethod
    def name(sq):
        """Square index → algebraic name e.g. 'e4'"""
        row, col = divmod(sq, 8)
        return "abcdefgh"[col] + str(8 - row)

    @staticmethod
    def from_name(s):
        """Algebraic name → square index"""
        col = "abcdefgh".index(s[0])
        row = 8 - int(s[1])
        return row * 8 + col

    # ── Piece access ─────────────────────────────────────────────────────────

    def piece_at(self, sq):
        return self.squares[sq]

    def color_at(self, sq):
        p = self.squares[sq]
        return p[0] if p != EMPTY else None

    def find_king(self, color):
        for sq, p in enumerate(self.squares):
            if p != EMPTY and p == (color, KING):
                return sq
        return None

    # ── Make / unmake move ───────────────────────────────────────────────────

    def make_move(self, move):
        """
        Apply a move to the board.
        move = (from_sq, to_sq, promotion_piece or None)
        Returns captured piece or EMPTY.
        """
        from_sq, to_sq, promo = move
        piece = self.squares[from_sq]
        color, ptype = piece
        captured = self.squares[to_sq]

        # Save state for unmake
        self.history.append((
            move, captured, self.en_passant,
            dict(self.castling), self.halfmove
        ))

        # Halfmove clock
        if captured != EMPTY or ptype == PAWN:
            self.halfmove = 0
        else:
            self.halfmove += 1

        # En passant capture
        ep_captured = EMPTY
        if ptype == PAWN and to_sq == self.en_passant and self.en_passant is not None:
            ep_sq = to_sq + (8 if color == WHITE else -8)
            ep_captured = self.squares[ep_sq]
            self.squares[ep_sq] = EMPTY

        # Set en passant square
        self.en_passant = None
        if ptype == PAWN and abs(to_sq - from_sq) == 16:
            self.en_passant = (from_sq + to_sq) // 2

        # Move piece
        self.squares[to_sq] = (color, promo) if promo else piece
        self.squares[from_sq] = EMPTY

        # Castling: move rook
        if ptype == KING:
            if to_sq - from_sq == 2:   # Kingside
                rook_from = from_sq + 3
                rook_to   = from_sq + 1
                self.squares[rook_to]   = self.squares[rook_from]
                self.squares[rook_from] = EMPTY
            elif from_sq - to_sq == 2: # Queenside
                rook_from = from_sq - 4
                rook_to   = from_sq - 1
                self.squares[rook_to]   = self.squares[rook_from]
                self.squares[rook_from] = EMPTY

        # Update castling rights
        self._update_castling_rights(from_sq, to_sq)

        # Fullmove counter
        if color == BLACK:
            self.fullmove += 1

        self.turn = -self.turn
        return captured if captured != EMPTY else ep_captured

    def unmake_move(self):
        """Revert the last move."""
        if not self.history:
            return
        move, captured, ep, castling, halfmove = self.history.pop()
        from_sq, to_sq, promo = move

        self.turn = -self.turn
        color = self.turn
        ptype = self.squares[to_sq][1] if promo is None else promo

        # Restore moved piece
        self.squares[from_sq] = (color, PAWN if promo else ptype)
        self.squares[to_sq]   = captured if captured != EMPTY else EMPTY

        # Restore en passant capture
        if ptype == PAWN and to_sq == ep and ep is not None:
            ep_sq = to_sq + (8 if color == WHITE else -8)
            self.squares[ep_sq] = (-color, PAWN)
            self.squares[to_sq] = EMPTY

        # Restore castling rook
        if ptype == KING:
            if to_sq - from_sq == 2:
                self.squares[from_sq + 3] = self.squares[from_sq + 1]
                self.squares[from_sq + 1] = EMPTY
            elif from_sq - to_sq == 2:
                self.squares[from_sq - 4] = self.squares[from_sq - 1]
                self.squares[from_sq - 1] = EMPTY

        self.en_passant = ep
        self.castling   = castling
        self.halfmove   = halfmove
        if color == BLACK:
            self.fullmove -= 1

    def _update_castling_rights(self, from_sq, to_sq):
        lost = {
            60: ['K', 'Q'], 56: ['Q'], 63: ['K'],   # White king/rooks
             4: ['k', 'q'],  0: ['q'],  7: ['k'],   # Black king/rooks
        }
        for sq in (from_sq, to_sq):
            for right in lost.get(sq, []):
                self.castling[right] = False

    

    def display(self):
        print("\n  a b c d e f g h")
        print("  ─────────────────")
        for row in range(8):
            rank = 8 - row
            line = f"{rank}│"
            for col in range(8):
                p = self.squares[row * 8 + col]
                sym = PIECE_SYMBOLS.get(p, '·') if p != EMPTY else '·'
                line += f" {sym}"
            print(line + f" │{rank}")
        print("  ─────────────────")
        print("  a b c d e f g h")
        turn_str = "White" if self.turn == WHITE else "Black"
        print(f"\n  Turn: {turn_str}  |  Move: {self.fullmove}\n")
