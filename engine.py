

from board import (
    EMPTY, PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING,
    WHITE, BLACK, PIECE_VALUES, Board
)
from evaluation import evaluate
from movegen import (
    legal_moves, pseudo_legal_moves,
    is_in_check, is_checkmate, is_stalemate
)
from opening_book import OpeningBook

INF = 10_000_000

# Transposition table flag constants
TT_EXACT = 0
TT_LOWER = 1
TT_UPPER = 2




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

   

    def init_hash(self, board):
        """Kept for compatibility: the board now maintains its own hash."""
        pass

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
            board.make_move(move)

            score = -self.quiescence(board, -beta, -alpha)

            board.unmake_move()

            if score >= beta:
                return beta
            if score > alpha:
                alpha = score

        return alpha

    # ── Alpha-Beta ───────────────────────────────────────────────────────────

    def alpha_beta(self, board, depth, alpha, beta, ply=0):
        self.nodes += 1

        if board.repetition_count() >= 2:
            return 0

        # TT probe
        entry = self.tt.get(board.hash)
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
            board.make_move(move)

            score = -self.alpha_beta(board, depth - 1, -beta, -alpha, ply + 1)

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
        self.tt[board.hash] = (depth, best, flag, best_move)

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
                board.make_move(move)

                score = -self.alpha_beta(board, d - 1, -beta, -alpha, 1)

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
