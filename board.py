# =============================================================================
# board.py — game state: squares, side to move, rights, make/unmake, hashing
# =============================================================================
#
# Square indexing (row-major, from White's point of view):
#
#     a  b  c  d  e  f  g  h
#  8  0  1  2  3  4  5  6  7
#  7  8  9 ...
#  1 56 57 58 59 60 61 62 63
#
# A piece is a tuple (color, piece_type); an empty square is EMPTY (0).
# A move is a tuple (from_sq, to_sq, promotion_piece_type or None).
#
# The board owns its Zobrist hash and updates it inside make_move, so the
# hash can never drift away from the position (the original engine kept it in
# the Engine and had to be told about every move, which caused bugs with
# promotions and en passant).
# =============================================================================

from board_constants import *          # noqa: F401,F403  (re-exported)
from board_constants import (
    EMPTY, PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING, WHITE, BLACK,
    PIECE_SYMBOLS, SYMBOL_TO_PIECE,
    CASTLE_WK, CASTLE_WQ, CASTLE_BK, CASTLE_BQ, ALL_CASTLING,
    A1, E1, H1, A8, E8, H8, START_FEN,
)
from zobrist import ZOBRIST, SIDE_KEY, CASTLE_KEYS, EP_KEYS, compute_hash, compute_pawn_hash
from pst import MG, EG, PHASE, full_psqt

PIECE_VALUES = {
    PAWN: 100, KNIGHT: 320, BISHOP: 330,
    ROOK: 500, QUEEN: 900, KING: 20000
}

# CASTLE_MASK[sq]: rights that survive a move touching sq (from or to).
CASTLE_MASK = [ALL_CASTLING] * 64
CASTLE_MASK[E1] = ALL_CASTLING & ~(CASTLE_WK | CASTLE_WQ)
CASTLE_MASK[H1] = ALL_CASTLING & ~CASTLE_WK
CASTLE_MASK[A1] = ALL_CASTLING & ~CASTLE_WQ
CASTLE_MASK[E8] = ALL_CASTLING & ~(CASTLE_BK | CASTLE_BQ)
CASTLE_MASK[H8] = ALL_CASTLING & ~CASTLE_BK
CASTLE_MASK[A8] = ALL_CASTLING & ~CASTLE_BQ

_CASTLE_CHARS = (('K', CASTLE_WK), ('Q', CASTLE_WQ),
                 ('k', CASTLE_BK), ('q', CASTLE_BQ))


class Board:
    """
    Full chess game state.

    squares      : list[64] of (color, piece_type) or EMPTY
    turn         : WHITE (1) or BLACK (-1)
    castling     : bitmask of CASTLE_WK | CASTLE_WQ | CASTLE_BK | CASTLE_BQ
    en_passant   : target square, set only when a capture there is possible
    halfmove     : plies since the last capture or pawn move (50-move rule)
    fullmove     : move number, incremented after Black moves
    king_sq      : {WHITE: sq, BLACK: sq}
    hash         : Zobrist hash of the current position
    hash_history : hashes of every position reached (for repetition)
    pawn_hash    : Zobrist hash of the pawns only (pawn-structure cache key)
    mg, eg, phase: incremental tapered material + piece-square sums (pst.py)
    history      : undo stack of (move, captured, ep, castling, halfmove,
                   hash, mg, eg, phase, pawn_hash)
    """

    def __init__(self, fen=START_FEN):
        self.set_fen(fen)

    # ── FEN ──────────────────────────────────────────────────────────────────

    def set_fen(self, fen):
        parts = fen.split()
        if len(parts) < 4:
            raise ValueError(f"bad FEN (need at least 4 fields): {fen!r}")
        placement, side, castle, ep = parts[:4]
        rows = placement.split('/')
        if len(rows) != 8:
            raise ValueError(f"bad FEN placement: {placement!r}")

        squares = [EMPTY] * 64
        for r, row in enumerate(rows):
            c = 0
            for ch in row:
                if ch.isdigit():
                    c += int(ch)
                elif ch in SYMBOL_TO_PIECE and c < 8:
                    squares[r * 8 + c] = SYMBOL_TO_PIECE[ch]
                    c += 1
                else:
                    raise ValueError(f"bad FEN character {ch!r}")
            if c != 8:
                raise ValueError(f"bad FEN rank {row!r}")
        if side not in ('w', 'b'):
            raise ValueError(f"bad side to move {side!r}")
        try:
            king_w = squares.index((WHITE, KING))
            king_b = squares.index((BLACK, KING))
        except ValueError:
            raise ValueError("FEN must contain both kings") from None

        self.squares = squares
        self.turn = WHITE if side == 'w' else BLACK
        self.castling = 0
        if castle != '-':
            for ch, bit in _CASTLE_CHARS:
                if ch in castle:
                    self.castling |= bit
        self.king_sq = {WHITE: king_w, BLACK: king_b}
        self.en_passant = None
        if ep != '-':
            ep_sq = self.from_name(ep)
            # Keep it only if the side to move has a pawn that can capture.
            pawn_sq = ep_sq + (8 if self.turn == WHITE else -8)
            if self._enemy_pawn_beside(pawn_sq, -self.turn):
                self.en_passant = ep_sq
        self.halfmove = int(parts[4]) if len(parts) > 4 else 0
        self.fullmove = int(parts[5]) if len(parts) > 5 else 1
        self.history = []
        self.hash = compute_hash(self)
        self.hash_history = [self.hash]
        self.pawn_hash = compute_pawn_hash(self)
        self.mg, self.eg, self.phase = full_psqt(self.squares)

    def fen(self):
        rows = []
        for r in range(8):
            row, empty = "", 0
            for c in range(8):
                p = self.squares[r * 8 + c]
                if p == EMPTY:
                    empty += 1
                else:
                    if empty:
                        row += str(empty)
                        empty = 0
                    row += PIECE_SYMBOLS[p]
            if empty:
                row += str(empty)
            rows.append(row)
        castle = "".join(ch for ch, bit in _CASTLE_CHARS
                         if self.castling & bit) or "-"
        ep = self.name(self.en_passant) if self.en_passant is not None else "-"
        side = 'w' if self.turn == WHITE else 'b'
        return f"{'/'.join(rows)} {side} {castle} {ep} {self.halfmove} {self.fullmove}"

    def copy(self):
        """Independent copy of the position (history is not copied)."""
        b = Board.__new__(Board)
        b.squares = self.squares[:]
        b.turn = self.turn
        b.castling = self.castling
        b.en_passant = self.en_passant
        b.halfmove = self.halfmove
        b.fullmove = self.fullmove
        b.king_sq = dict(self.king_sq)
        b.hash = self.hash
        b.hash_history = self.hash_history[:]
        b.pawn_hash = self.pawn_hash
        b.mg, b.eg, b.phase = self.mg, self.eg, self.phase
        b.history = []
        return b

    # ── Square helpers ───────────────────────────────────────────────────────

    @staticmethod
    def sq(row, col):
        """(row 0=rank8, col 0=a) -> square index 0-63"""
        return row * 8 + col

    @staticmethod
    def rc(sq):
        """Square index -> (row, col)"""
        return divmod(sq, 8)

    @staticmethod
    def name(sq):
        """Square index -> algebraic name e.g. 'e4'"""
        row, col = divmod(sq, 8)
        return "abcdefgh"[col] + str(8 - row)

    @staticmethod
    def from_name(s):
        """Algebraic name -> square index"""
        if len(s) != 2 or s[0] not in "abcdefgh" or s[1] not in "12345678":
            raise ValueError(f"bad square name {s!r}")
        return (8 - int(s[1])) * 8 + "abcdefgh".index(s[0])

    # ── Piece access ─────────────────────────────────────────────────────────

    def piece_at(self, sq):
        return self.squares[sq]

    def color_at(self, sq):
        p = self.squares[sq]
        return p[0] if p != EMPTY else None

    def find_king(self, color):
        return self.king_sq[color]

    def _enemy_pawn_beside(self, sq, color):
        """True if a pawn of -color stands directly left or right of sq."""
        enemy_pawn = (-color, PAWN)
        col = sq & 7
        if col > 0 and self.squares[sq - 1] == enemy_pawn:
            return True
        if col < 7 and self.squares[sq + 1] == enemy_pawn:
            return True
        return False

    # ── Make / unmake move ───────────────────────────────────────────────────

    def make_move(self, move):
        """
        Apply a pseudo-legal move (from_sq, to_sq, promo).
        Returns the captured piece (including an en-passant pawn) or EMPTY.
        """
        from_sq, to_sq, promo = move
        sq = self.squares
        piece = sq[from_sq]
        color, ptype = piece
        captured = sq[to_sq]
        h = self.hash
        mg, eg, ph = self.mg, self.eg, self.phase

        self.history.append((move, captured, self.en_passant,
                             self.castling, self.halfmove, h,
                             mg, eg, ph, self.pawn_hash))

        # Lift the moving piece
        h ^= ZOBRIST[piece][from_sq]
        mg -= MG[piece][from_sq]
        eg -= EG[piece][from_sq]
        sq[from_sq] = EMPTY

        # Captures (en passant removes a pawn that is not on to_sq)
        cap_sq = to_sq
        if ptype == PAWN and to_sq == self.en_passant:
            cap_sq = to_sq + (8 if color == WHITE else -8)
            captured = sq[cap_sq]
            sq[cap_sq] = EMPTY
        if captured != EMPTY:
            h ^= ZOBRIST[captured][cap_sq]
            mg -= MG[captured][cap_sq]
            eg -= EG[captured][cap_sq]
            ph -= PHASE[captured]
            if captured[1] == PAWN:
                self.pawn_hash ^= ZOBRIST[captured][cap_sq]

        # Drop the piece (or the promoted piece) on to_sq
        placed = (color, promo) if promo else piece
        sq[to_sq] = placed
        h ^= ZOBRIST[placed][to_sq]
        mg += MG[placed][to_sq]
        eg += EG[placed][to_sq]
        if promo:
            ph += PHASE[placed]
        if ptype == PAWN:
            self.pawn_hash ^= ZOBRIST[piece][from_sq]
            if not promo:
                self.pawn_hash ^= ZOBRIST[piece][to_sq]

        # King moves: track the king, and move the rook when castling
        if ptype == KING:
            self.king_sq[color] = to_sq
            if to_sq - from_sq == 2:
                rook_from, rook_to = from_sq + 3, from_sq + 1
            elif from_sq - to_sq == 2:
                rook_from, rook_to = from_sq - 4, from_sq - 1
            else:
                rook_from = None
            if rook_from is not None:
                rook = sq[rook_from]
                sq[rook_to] = rook
                sq[rook_from] = EMPTY
                h ^= ZOBRIST[rook][rook_from] ^ ZOBRIST[rook][rook_to]
                mg += MG[rook][rook_to] - MG[rook][rook_from]
                eg += EG[rook][rook_to] - EG[rook][rook_from]

        # Castling rights
        old_rights = self.castling
        new_rights = old_rights & CASTLE_MASK[from_sq] & CASTLE_MASK[to_sq]
        if new_rights != old_rights:
            h ^= CASTLE_KEYS[old_rights] ^ CASTLE_KEYS[new_rights]
            self.castling = new_rights

        # En passant square (only if the opponent can actually capture)
        if self.en_passant is not None:
            h ^= EP_KEYS[self.en_passant & 7]
            self.en_passant = None
        if ptype == PAWN and (to_sq - from_sq == 16 or from_sq - to_sq == 16):
            if self._enemy_pawn_beside(to_sq, color):
                self.en_passant = (from_sq + to_sq) >> 1
                h ^= EP_KEYS[self.en_passant & 7]

        # Clocks
        if captured != EMPTY or ptype == PAWN:
            self.halfmove = 0
        else:
            self.halfmove += 1
        if color == BLACK:
            self.fullmove += 1

        self.turn = -color
        h ^= SIDE_KEY
        self.hash = h
        self.hash_history.append(h)
        self.mg, self.eg, self.phase = mg, eg, ph
        return captured

    def unmake_move(self):
        """Revert the last move made with make_move."""
        if not self.history:
            return
        (move, captured, ep, castling, halfmove, h,
         self.mg, self.eg, self.phase, self.pawn_hash) = self.history.pop()
        self.hash_history.pop()
        from_sq, to_sq, promo = move
        color = -self.turn
        self.turn = color
        sq = self.squares

        moved = sq[to_sq]
        piece = (color, PAWN) if promo else moved
        sq[from_sq] = piece

        if piece[1] == PAWN and to_sq == ep:
            # Undo en passant: the captured pawn sits behind to_sq
            sq[to_sq] = EMPTY
            sq[to_sq + (8 if color == WHITE else -8)] = (-color, PAWN)
        else:
            sq[to_sq] = captured

        if piece[1] == KING:
            self.king_sq[color] = from_sq
            if to_sq - from_sq == 2:
                sq[from_sq + 3] = sq[from_sq + 1]
                sq[from_sq + 1] = EMPTY
            elif from_sq - to_sq == 2:
                sq[from_sq - 4] = sq[from_sq - 1]
                sq[from_sq - 1] = EMPTY

        self.en_passant = ep
        self.castling = castling
        self.halfmove = halfmove
        self.hash = h
        if color == BLACK:
            self.fullmove -= 1

    def make_null(self):
        """Pass the turn (used by null-move pruning). Never call when in check."""
        self.history.append((None, EMPTY, self.en_passant,
                             self.castling, self.halfmove, self.hash,
                             self.mg, self.eg, self.phase, self.pawn_hash))
        h = self.hash
        if self.en_passant is not None:
            h ^= EP_KEYS[self.en_passant & 7]
            self.en_passant = None
        self.turn = -self.turn
        self.halfmove = 0          # also stops repetition scans at the null move
        h ^= SIDE_KEY
        self.hash = h
        self.hash_history.append(h)

    def unmake_null(self):
        _, _, ep, castling, halfmove, h, _, _, _, _ = self.history.pop()
        self.hash_history.pop()
        self.turn = -self.turn
        self.en_passant = ep
        self.castling = castling
        self.halfmove = halfmove
        self.hash = h

    # ── Draw rules ───────────────────────────────────────────────────────────

    def repetition_count(self):
        """
        How many earlier positions equal the current one. Only positions since
        the last irreversible move can repeat, and only every second ply (same
        side to move), so the scan is short.
        """
        hh = self.hash_history
        h = self.hash
        count = 0
        stop = len(hh) - 1 - self.halfmove
        if stop < 0:
            stop = 0
        i = len(hh) - 3
        while i >= stop:
            if hh[i] == h:
                count += 1
            i -= 2
        return count

    def is_insufficient_material(self):
        """K v K, K+minor v K, and K+B v K+B with bishops on one colour."""
        minors = []
        for s, p in enumerate(self.squares):
            if p == EMPTY or p[1] == KING:
                continue
            if p[1] in (PAWN, ROOK, QUEEN):
                return False
            minors.append((p, s))
            if len(minors) > 2:
                return False
        if len(minors) <= 1:
            return True
        (p1, s1), (p2, s2) = minors
        if p1[1] == BISHOP and p2[1] == BISHOP and p1[0] != p2[0]:
            colour1 = ((s1 >> 3) + (s1 & 7)) & 1
            colour2 = ((s2 >> 3) + (s2 & 7)) & 1
            return colour1 == colour2
        return False

    # ── Display ──────────────────────────────────────────────────────────────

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
