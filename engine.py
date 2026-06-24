

from board import (
    EMPTY, PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING,
    WHITE, BLACK, PIECE_VALUES, PST, Board
)
from movegen import (
    legal_moves, pseudo_legal_moves,
    is_in_check, is_checkmate, is_stalemate
)
from zobrist import compute_hash, piece_key, SIDE_KEY, CASTLE_KEYS, EP_KEYS
from opening_book import OpeningBook

INF = 10_000_000

# Transposition table flag constants
TT_EXACT = 0
TT_LOWER = 1
TT_UPPER = 2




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




def move_score(board, move, killers=None):
    from_sq, to_sq, promo = move
    attacker = board.squares[from_sq]
    victim   = board.squares[to_sq]
    score    = 0
    if victim != EMPTY:
        score = 10 * PIECE_VALUES[victim[1]] - PIECE_VALUES[attacker[1]]
    if promo:
        score += PIECE_VALUES[promo]
    if killers and move in killers:
        score += 500
    return score




class Engine:
    def __init__(self, depth=4):
        self.depth       = depth
        self.nodes       = 0
        self.book        = OpeningBook()
        self.game_moves  = []          # (from_sq, to_sq) history for book
        self.tt          = {}          # hash → (depth, score, flag, best_move)
        self.killers     = [[] for _ in range(64)]
        self._hash       = 0
        self._pos_history = []         # hash stack for repetition detection

   

    def init_hash(self, board):
        self._hash = compute_hash(board)
        self._pos_history = [self._hash]

    def _push_hash(self, board, move, captured, ep_before, castling_before):
        """Incrementally update hash after make_move(), push to history."""
        from_sq, to_sq, promo = move
        moved  = board.squares[to_sq]           
        color  = moved[0]
        orig   = (color, promo if promo else moved[1])

        h = self._hash
        h ^= piece_key(orig, from_sq)           
        h ^= piece_key(moved, to_sq)          

        if captured != EMPTY:
            h ^= piece_key(captured, to_sq)

        # En-passant captured pawn (not on to_sq)
        if orig[1] == PAWN and ep_before is not None and to_sq == ep_before:
            ep_sq = to_sq + (8 if color == WHITE else -8)
            h ^= piece_key((-color, PAWN), ep_sq)
          

        # Castling rook
        if orig[1] == KING:
            rook = (color, ROOK)
            if to_sq - from_sq == 2:
                h ^= piece_key(rook, from_sq + 3)
                h ^= piece_key(rook, from_sq + 1)
            elif from_sq - to_sq == 2:
                h ^= piece_key(rook, from_sq - 4)
                h ^= piece_key(rook, from_sq - 1)

        h ^= SIDE_KEY

        for right in ('K', 'Q', 'k', 'q'):
            if castling_before[right] != board.castling[right]:
                h ^= CASTLE_KEYS[right]

        if ep_before is not None:
            h ^= EP_KEYS[ep_before % 8]
        if board.en_passant is not None:
            h ^= EP_KEYS[board.en_passant % 8]

        self._hash = h
        self._pos_history.append(h)

    def _pop_hash(self):
        self._pos_history.pop()
        self._hash = self._pos_history[-1] if self._pos_history else 0

    def _is_threefold(self):
        return self._pos_history.count(self._hash) >= 3

   

    def quiescence(self, board, alpha, beta):
        self.nodes += 1
        stand_pat = evaluate(board) * board.turn

        if stand_pat >= beta:
            return beta
        if stand_pat > alpha:
            alpha = stand_pat

        captures = [m for m in legal_moves(board) if board.squares[m[1]] != EMPTY]
        captures.sort(key=lambda m: move_score(board, m), reverse=True)

        for move in captures:
            ep_before       = board.en_passant
            castling_before = dict(board.castling)
            captured        = board.make_move(move)
            self._push_hash(board, move, captured, ep_before, castling_before)

            score = -self.quiescence(board, -beta, -alpha)

            self._pop_hash()
            board.unmake_move()

            if score >= beta:
                return beta
            if score > alpha:
                alpha = score

        return alpha

    # ── Alpha-Beta ───────────────────────────────────────────────────────────

    def alpha_beta(self, board, depth, alpha, beta, ply=0):
        self.nodes += 1

        if self._is_threefold():
            return 0

        # TT probe
        entry = self.tt.get(self._hash)
        if entry and entry[0] >= depth:
            d, sc, flag, _ = entry
            if flag == TT_EXACT:
                return sc
            if flag == TT_LOWER:
                alpha = max(alpha, sc)
            if flag == TT_UPPER:
                beta  = min(beta, sc)
            if alpha >= beta:
                return sc

        if is_checkmate(board, board.turn):
            return -INF + ply
        if is_stalemate(board, board.turn):
            return 0
        if board.halfmove >= 100:
            return 0
        if depth == 0:
            return self.quiescence(board, alpha, beta)

        moves = legal_moves(board)
        if not moves:
            return 0

        killers = self.killers[ply] if ply < 64 else []
        moves.sort(key=lambda m: move_score(board, m, killers), reverse=True)

        best       = -INF
        best_move  = moves[0]
        orig_alpha = alpha

        for move in moves:
            ep_before       = board.en_passant
            castling_before = dict(board.castling)
            captured        = board.make_move(move)
            self._push_hash(board, move, captured, ep_before, castling_before)

            score = -self.alpha_beta(board, depth - 1, -beta, -alpha, ply + 1)

            self._pop_hash()
            board.unmake_move()

            if score > best:
                best      = score
                best_move = move
            if score > alpha:
                alpha = score
            if alpha >= beta:
                if board.squares[move[1]] == EMPTY and ply < 64:
                    kl = self.killers[ply]
                    if move not in kl:
                        self.killers[ply] = ([move] + kl)[:2]
                break

        flag = TT_EXACT
        if best <= orig_alpha:
            flag = TT_UPPER
        elif best >= beta:
            flag = TT_LOWER
        self.tt[self._hash] = (depth, best, flag, best_move)

        return best

    # ── Public ───────────────────────────────────────────────────────────────

    def find_best_move(self, board):
        self.nodes   = 0
        self.killers = [[] for _ in range(64)]

        moves = legal_moves(board)
        if not moves:
            return None

        # Opening book
        book_move = self.book.lookup(self.game_moves)
        if book_move and book_move in moves:
            print("[book]", end=" ")
            return book_move

        if not self._pos_history:
            self.init_hash(board)

        mate = self._find_mate_in_one(board, moves)
        if mate:
            return mate

        best_m = moves[0]

        for d in range(1, self.depth + 1):
            curr_best_m  = moves[0]
            curr_best_sc = -INF
            alpha, beta  = -INF, INF

            moves.sort(key=lambda m: move_score(board, m), reverse=True)

            for move in moves:
                ep_before       = board.en_passant
                castling_before = dict(board.castling)
                captured        = board.make_move(move)
                self._push_hash(board, move, captured, ep_before, castling_before)

                score = -self.alpha_beta(board, d - 1, -beta, -alpha, 1)

                self._pop_hash()
                board.unmake_move()

                if score > curr_best_sc:
                    curr_best_sc = score
                    curr_best_m  = move
                if score > alpha:
                    alpha = score

            best_m = curr_best_m

        return best_m

    def register_move(self, move):
        """Must be called after every move (both sides) to track opening book."""
        self.game_moves.append((move[0], move[1]))
        # Also push hash if we have history
        # (main.py calls init_hash at start)

    def _find_mate_in_one(self, board, moves):
        for move in moves:
            board.make_move(move)
            if is_checkmate(board, board.turn):
                board.unmake_move()
                return move
            board.unmake_move()
        return None

    def get_stats(self):
        return f"Nodes: {self.nodes:,}  |  TT: {len(self.tt):,}"
