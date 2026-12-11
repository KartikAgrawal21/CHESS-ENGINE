# =============================================================================
# engine.py — search: iterative deepening, alpha-beta (negamax), quiescence
# =============================================================================
#
# Overview of one search (Engine.search):
#
#   for depth = 1, 2, 3 ...                     iterative deepening
#       score = root search, maybe inside an aspiration window
#       report info (depth, score, nodes, pv)
#       stop if the time budget says another iteration will not finish
#
#   alpha_beta(depth, alpha, beta)               negamax + alpha-beta
#       draw checks, mate-distance pruning
#       transposition table probe (cutoff or best-move hint)
#       null-move pruning                        [option NullMove]
#       generate + order moves: TT move, captures (MVV-LVA), killers, history
#       first move full window, the rest with a null window, re-searching
#       when they beat alpha                     [option PVS]
#       late quiet moves searched shallower      [option LMR]
#       store result in the transposition table
#
#   quiescence(alpha, beta)                      captures only at the horizon
#
# Scores are centipawns from the side to move's point of view (negamax).
# Mate is MATE - plies_to_mate, so faster mates score higher.
#
# Search features can be toggled (Engine.options / UCI setoption) so that
# their effect on strength can be measured by playing matches (tools/match.py).
# =============================================================================

import math
import threading
import time

from board import EMPTY, PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING, WHITE, Board
from movegen import generate_moves, filter_legal, is_in_check, legal_moves
from evaluation import evaluate
from opening_book import OpeningBook
from tt import TranspositionTable, EXACT, LOWER, UPPER, MATE, MATE_BOUND, score_from_tt

INF = 1_000_000
MAX_PLY = 64

# Ordering values used by MVV-LVA (most valuable victim, least valuable attacker)
ORDER_VALUE = {PAWN: 100, KNIGHT: 320, BISHOP: 330, ROOK: 500, QUEEN: 900, KING: 0}

# Move-ordering score bands (higher is searched first)
_TT_MOVE = 10_000_000
_CAPTURE = 1_000_000
_KILLER1 = 900_000
_KILLER2 = 800_000

# LMR reduction table: R(depth, move_number) = 0.75 + ln(d) * ln(m) / 2.25
_LMR = [[0] * 64 for _ in range(MAX_PLY)]
for _d in range(1, MAX_PLY):
    for _m in range(1, 64):
        _LMR[_d][_m] = int(0.75 + math.log(_d) * math.log(_m) / 2.25)

# Defaults chosen from measured matches (docs/RESULTS.md): all four pruning
# features together beat all-off by +72 Elo (95% CI +28..+119, 200 games).
DEFAULT_OPTIONS = {
    "OwnBook": True,
    "NullMove": True,
    "LMR": True,
    "PVS": True,
    "Aspiration": True,
    "Killers": True,
    "History": True,
}


class SearchStopped(Exception):
    """Raised inside the search when time is up or 'stop' was received."""


class Engine:
    def __init__(self, depth=4, hash_mb=32, options=None):
        self.depth = depth                 # default depth for find_best_move
        self.tt = TranspositionTable(hash_mb)
        self.book = OpeningBook()
        self.options = dict(DEFAULT_OPTIONS)
        if options:
            self.options.update(options)
        self.stop_event = threading.Event()
        self.nodes = 0
        self.last_info = {}
        self._reset_heuristics()

    # ── Public API ───────────────────────────────────────────────────────────

    def new_game(self):
        self.tt.clear()
        self._reset_heuristics()

    def find_best_move(self, board, movetime=None):
        """Convenience wrapper used by the CLI: best move or None."""
        return self.search(board, depth=self.depth, movetime=movetime)

    def search(self, board, depth=None, movetime=None, nodes=None,
               wtime=None, btime=None, winc=0, binc=0, movestogo=None,
               infinite=False, info=None):
        """
        Iterative-deepening search. Returns the best move (or None if there
        is no legal move). `info` is an optional callback receiving a dict
        after every completed iteration.
        """
        self.stop_event.clear()
        root_moves = legal_moves(board)
        if not root_moves:
            return None

        if self.options["OwnBook"] and not infinite:
            book_move = self.book.lookup(board)
            if book_move is not None:
                self.last_info = {"book": True}
                return book_move

        self._start = time.perf_counter()
        self._soft, self._hard = self._time_budget(
            board.turn, movetime, wtime, btime, winc, binc, movestogo, infinite)
        self._node_limit = nodes
        self.nodes = 0
        self.seldepth = 0
        self.tt.new_search()
        self._age_history()

        self._completed = 0
        max_depth = depth if depth else MAX_PLY - 1
        best_move = root_moves[0]
        if len(root_moves) == 1 and not infinite and depth is None:
            max_depth = 1                  # forced move: don't waste time
        score = 0

        for d in range(1, max_depth + 1):
            try:
                score = self._search_root(board, d, score)
            except SearchStopped:
                break
            self._completed = d
            pv = self._pv[0]
            if pv:
                best_move = pv[0]
            elapsed = time.perf_counter() - self._start
            self.last_info = {
                "depth": d, "seldepth": self.seldepth, "score": score,
                "nodes": self.nodes, "time": elapsed,
                "nps": int(self.nodes / elapsed) if elapsed > 0 else 0,
                "pv": list(pv), "hashfull": self.tt.hashfull(),
            }
            if info:
                info(self.last_info)
            if abs(score) >= MATE_BOUND and not infinite:
                break                      # mate found: deeper search won't change it
            if self._soft is not None and elapsed > self._soft * 0.5:
                break                      # next iteration would likely not finish
        return best_move

    def stop(self):
        self.stop_event.set()

    def register_move(self, move):
        """Kept for compatibility with older callers; nothing to track now."""

    def get_stats(self):
        i = self.last_info
        if i.get("book"):
            return "book move"
        return (f"depth {i.get('depth', 0)}  nodes {self.nodes:,}  "
                f"nps {i.get('nps', 0):,}  score {format_score(i.get('score', 0))}")

    # ── Time management ──────────────────────────────────────────────────────

    def _time_budget(self, turn, movetime, wtime, btime, winc, binc,
                     movestogo, infinite):
        """
        Returns (soft, hard) seconds. The hard limit aborts the search; the
        soft limit stops iterative deepening between iterations.
        """
        if infinite:
            return None, None
        if movetime is not None:
            t = movetime / 1000.0
            return t, t
        remaining = wtime if turn == WHITE else btime
        if remaining is None:
            return None, None
        inc = (winc if turn == WHITE else binc) or 0
        remaining /= 1000.0
        inc /= 1000.0
        moves_left = movestogo if movestogo else 30
        soft = remaining / moves_left + inc * 0.75
        soft = min(soft, remaining * 0.25)
        hard = min(soft * 3, remaining * 0.4)
        return soft, max(hard, 0.01)

    def _check_limits(self):
        if self.stop_event.is_set():
            raise SearchStopped
        if not self._completed:
            return                         # always finish depth 1: we need a move
        if self._node_limit is not None and self.nodes >= self._node_limit:
            raise SearchStopped
        if self._hard is not None and time.perf_counter() - self._start >= self._hard:
            raise SearchStopped

    # ── Heuristic tables ─────────────────────────────────────────────────────

    def _reset_heuristics(self):
        self.killers = [[None, None] for _ in range(MAX_PLY + 1)]
        # history[side][from * 64 + to]: how often this quiet move caused a cutoff
        self.history = {1: [0] * 4096, -1: [0] * 4096}
        self._pv = [[] for _ in range(MAX_PLY + 1)]

    def _age_history(self):
        for side in (1, -1):
            h = self.history[side]
            for i in range(4096):
                h[i] >>= 1
        self.killers = [[None, None] for _ in range(MAX_PLY + 1)]

    # ── Root ─────────────────────────────────────────────────────────────────

    def _search_root(self, board, depth, prev_score):
        if not self.options["Aspiration"] or depth < 4 or abs(prev_score) >= MATE_BOUND:
            return self.alpha_beta(board, depth, -INF, INF, 0)
        # Aspiration window: guess the score is near the last one; widen on failure.
        window = 40
        alpha, beta = prev_score - window, prev_score + window
        while True:
            score = self.alpha_beta(board, depth, alpha, beta, 0)
            if score <= alpha:
                alpha = max(-INF, alpha - window * 2)
            elif score >= beta:
                beta = min(INF, beta + window * 2)
            else:
                return score
            window *= 2
            if window > 1000:
                alpha, beta = -INF, INF

    # ── Alpha-beta ───────────────────────────────────────────────────────────

    def alpha_beta(self, board, depth, alpha, beta, ply, can_null=True):
        self._pv[ply] = []
        self.nodes += 1
        if self.nodes & 1023 == 0:
            self._check_limits()
        if ply > self.seldepth:
            self.seldepth = ply

        color = board.turn
        if ply > 0:
            # Draws: fifty-move rule, and any repetition inside the search
            # (if a position can repeat once, it can repeat three times).
            if board.halfmove >= 100 or board.repetition_count() >= 1:
                return 0
            # Mate-distance pruning: a mate found closer to the root wins.
            alpha = max(alpha, -MATE + ply)
            beta = min(beta, MATE - ply - 1)
            if alpha >= beta:
                return alpha
            if ply >= MAX_PLY:
                return evaluate(board) * color

        in_check = is_in_check(board, color)
        if in_check:
            depth += 1                     # check extension
        if depth <= 0:
            return self.quiescence(board, alpha, beta, ply)

        pv_node = beta - alpha > 1

        # Transposition table
        tt_move = None
        entry = self.tt.probe(board.hash)
        if entry is not None:
            _, e_depth, e_score, e_flag, tt_move, _ = entry
            if ply > 0 and not pv_node and e_depth >= depth:
                s = score_from_tt(e_score, ply)
                if (e_flag == EXACT or (e_flag == LOWER and s >= beta)
                        or (e_flag == UPPER and s <= alpha)):
                    return s

        # Null-move pruning: if passing still leaves us >= beta, a real move
        # almost surely does too. Unsafe in zugzwang, so skipped without pieces.
        if (self.options["NullMove"] and can_null and not pv_node and not in_check
                and depth >= 3 and _has_pieces(board, color)
                and evaluate(board) * color >= beta):
            r = 3 if depth >= 6 else 2
            board.make_null()
            try:
                score = -self.alpha_beta(board, depth - 1 - r, -beta, -beta + 1,
                                         ply + 1, False)
            finally:
                board.unmake_null()
            if score >= beta:
                return beta if score >= MATE_BOUND else score

        moves = filter_legal(board, generate_moves(board, color), color, in_check)
        if not moves:
            return -MATE + ply if in_check else 0

        self._order_moves(board, moves, tt_move, ply)

        best_score = -INF
        best_move = moves[0]
        orig_alpha = alpha
        sq = board.squares
        use_pvs = self.options["PVS"]
        use_lmr = self.options["LMR"]
        killers = self.killers[ply]

        for i, move in enumerate(moves):
            quiet = sq[move[1]] == EMPTY and move[2] is None and not (
                move[1] == board.en_passant and sq[move[0]][1] == PAWN)
            board.make_move(move)
            try:
                if i == 0:
                    score = -self.alpha_beta(board, depth - 1, -beta, -alpha, ply + 1)
                else:
                    reduction = 0
                    if (use_lmr and depth >= 3 and i >= 3 and quiet and not in_check
                            and move not in killers
                            and not is_in_check(board, board.turn)):
                        reduction = min(_LMR[min(depth, MAX_PLY - 1)][min(i, 63)],
                                        depth - 2)
                    if use_pvs:
                        score = -self.alpha_beta(board, depth - 1 - reduction,
                                                 -alpha - 1, -alpha, ply + 1)
                        if score > alpha and reduction:
                            score = -self.alpha_beta(board, depth - 1,
                                                     -alpha - 1, -alpha, ply + 1)
                        if alpha < score < beta:
                            score = -self.alpha_beta(board, depth - 1,
                                                     -beta, -alpha, ply + 1)
                    else:
                        score = -self.alpha_beta(board, depth - 1 - reduction,
                                                 -beta, -alpha, ply + 1)
                        if score > alpha and reduction:
                            score = -self.alpha_beta(board, depth - 1,
                                                     -beta, -alpha, ply + 1)
            finally:
                board.unmake_move()

            if score > best_score:
                best_score = score
                best_move = move
                if score > alpha:
                    alpha = score
                    self._pv[ply] = [move] + self._pv[ply + 1]
                    if alpha >= beta:
                        if quiet:
                            self._record_cutoff(move, color, depth, ply)
                        break

        if best_score >= beta:
            flag = LOWER
        elif best_score > orig_alpha:
            flag = EXACT
        else:
            flag = UPPER
        self.tt.store(board.hash, depth, best_score, flag, best_move, ply)
        return best_score

    # ── Quiescence ───────────────────────────────────────────────────────────

    def quiescence(self, board, alpha, beta, ply, qdepth=0):
        """
        Search captures (and queen promotions) until the position is quiet,
        so the static evaluation is never taken in the middle of an exchange.
        At the first quiescence ply a side in check searches every evasion
        (so mates at the horizon are seen); deeper, checks are ignored, which
        keeps capture-check-evasion chains from exploding the tree.
        """
        self.nodes += 1
        if self.nodes & 1023 == 0:
            self._check_limits()
        if ply > self.seldepth:
            self.seldepth = ply

        color = board.turn
        in_check = qdepth == 0 and is_in_check(board, color)
        if ply >= MAX_PLY:
            return evaluate(board) * color

        if in_check:
            moves = filter_legal(board, generate_moves(board, color), color, True)
            if not moves:
                return -MATE + ply
            best = -INF
        else:
            stand_pat = evaluate(board) * color
            if stand_pat >= beta:
                return stand_pat
            if stand_pat > alpha:
                alpha = stand_pat
            best = stand_pat
            moves = filter_legal(board, generate_moves(board, color, True), color, False)

        sq = board.squares
        scored = []
        for m in moves:
            victim = sq[m[1]]
            v = ORDER_VALUE[victim[1]] if victim != EMPTY else (100 if m[1] == board.en_passant else 0)
            if m[2]:
                v += ORDER_VALUE[m[2]]
            # Delta pruning: even winning this piece cannot reach alpha.
            if not in_check and best + v + 200 < alpha and not m[2]:
                continue
            scored.append((v * 10 - ORDER_VALUE[sq[m[0]][1]], m))
        scored.sort(key=_first, reverse=True)

        for _, move in scored:
            board.make_move(move)
            try:
                score = -self.quiescence(board, -beta, -alpha, ply + 1, qdepth + 1)
            finally:
                board.unmake_move()
            if score > best:
                best = score
                if score > alpha:
                    alpha = score
                    if alpha >= beta:
                        break
        return best

    # ── Move ordering ────────────────────────────────────────────────────────

    def _order_moves(self, board, moves, tt_move, ply):
        sq = board.squares
        k1, k2 = self.killers[ply] if self.options["Killers"] else (None, None)
        hist = self.history[board.turn] if self.options["History"] else None
        ep = board.en_passant
        keys = {}
        for m in moves:
            if m == tt_move:
                s = _TT_MOVE
            else:
                frm, to, promo = m
                victim = sq[to]
                attacker = sq[frm][1]
                if victim != EMPTY or (to == ep and attacker == PAWN):
                    v = ORDER_VALUE[victim[1]] if victim != EMPTY else 100
                    s = _CAPTURE + v * 10 - ORDER_VALUE[attacker]
                    if promo:
                        s += ORDER_VALUE[promo] * 10
                elif promo:
                    s = _CAPTURE + ORDER_VALUE[promo] * 10 if promo == QUEEN else promo
                elif m == k1:
                    s = _KILLER1
                elif m == k2:
                    s = _KILLER2
                else:
                    s = hist[frm * 64 + to] if hist else 0
            keys[m] = s
        moves.sort(key=keys.__getitem__, reverse=True)

    def _record_cutoff(self, move, color, depth, ply):
        if self.options["Killers"]:
            k = self.killers[ply]
            if k[0] != move:
                k[1] = k[0]
                k[0] = move
        if self.options["History"]:
            h = self.history[color]
            idx = move[0] * 64 + move[1]
            h[idx] += depth * depth
            if h[idx] > 400_000:           # keep below the killer band
                for i in range(4096):
                    h[i] >>= 1


def _first(pair):
    return pair[0]


def _has_pieces(board, color):
    """True if `color` has a piece other than pawns and king (null-move guard)."""
    for p in board.squares:
        if p != EMPTY and p[0] == color and p[1] in (KNIGHT, BISHOP, ROOK, QUEEN):
            return True
    return False


def format_score(score):
    """Human-readable score: '+0.35' or 'M3' / '-M2'."""
    if abs(score) >= MATE_BOUND:
        plies = MATE - abs(score)
        n = (plies + 1) // 2
        return f"M{n}" if score > 0 else f"-M{n}"
    return f"{score / 100:+.2f}"


def uci_score(score):
    """UCI score string: 'cp 35' or 'mate 3' / 'mate -2'."""
    if abs(score) >= MATE_BOUND:
        plies = MATE - abs(score)
        n = (plies + 1) // 2
        return f"mate {n if score > 0 else -n}"
    return f"cp {score}"
