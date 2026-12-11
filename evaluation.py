# =============================================================================
# evaluation.py — static evaluation, centipawns from White's point of view
# =============================================================================
#
# Every term is a (middlegame, endgame) pair; the two totals are blended by
# game phase (tapered evaluation, see pst.py):
#
#   material + piece-square tables   incremental in Board (board.mg/eg/phase)
#   pawn structure                   doubled, isolated, passed (by rank);
#                                    cached by board.pawn_hash
#   mobility                         reachable squares per piece, around a
#                                    typical count
#   rooks                            open / half-open files
#   bishop pair
#   king safety (middlegame)         pawn shield + attackers near the king
#   endgame helpers                  drawish material scaled down; "mop-up"
#                                    drives a bare king to the edge
#   tempo                            small bonus for the side to move
#
# The search (engine.py) multiplies the result by board.turn (negamax).
# =============================================================================

from board import EMPTY, PAWN, KNIGHT, BISHOP, ROOK, QUEEN, KING, WHITE, BLACK
from movegen import KNIGHT_TARGETS, KING_TARGETS, BISHOP_RAYS, ROOK_RAYS, QUEEN_RAYS
from pst import MAX_PHASE, EG_VALUE

# ── Weights (mg, eg) ─────────────────────────────────────────────────────────
DOUBLED_PAWN = (-10, -20)
ISOLATED_PAWN = (-10, -15)
# passed-pawn bonus by rank: index 1 = pawn's home rank (2nd) ... 6 = seventh rank
PASSED_MG = [0, 0, 5, 10, 20, 35, 60, 0]
PASSED_EG = [0, 5, 15, 30, 50, 85, 130, 0]
BISHOP_PAIR = (30, 50)
ROOK_OPEN_FILE = (25, 10)
ROOK_HALF_OPEN = (12, 6)
# mobility: (mg, eg) per square above / below a typical count
MOBILITY = {KNIGHT: (4, 4, 4), BISHOP: (5, 5, 7), ROOK: (2, 4, 7), QUEEN: (1, 2, 14)}
SHIELD_MISSING = 12          # mg penalty per missing shield pawn
ATTACK_UNITS = {KNIGHT: 2, BISHOP: 2, ROOK: 3, QUEEN: 5}
TEMPO = 10

# King zone: king square plus its neighbours
KING_ZONE = [frozenset(KING_TARGETS[s] + [s]) for s in range(64)]
# Manhattan distance from the centre, for mop-up
CENTER_DIST = [max(3 - (s >> 3), (s >> 3) - 4) + max(3 - (s & 7), (s & 7) - 4)
               for s in range(64)]

_PAWN_CACHE = {}
_PAWN_CACHE_LIMIT = 200_000


# ── Pawn structure (depends on pawns only, so it is cached) ──────────────────

def _pawn_structure(squares):
    """(mg, eg, white_pawns_per_file, black_pawns_per_file)."""
    wfile = [0] * 8
    bfile = [0] * 8
    wmax = [-1] * 8              # most backward (largest row) white pawn per file
    bmin = [8] * 8               # most backward (smallest row) black pawn per file
    wmin = [8] * 8               # most advanced white pawn per file
    bmax = [-1] * 8              # most advanced black pawn per file
    pawns = []
    for s, p in enumerate(squares):
        if p != EMPTY and p[1] == PAWN:
            r, c = s >> 3, s & 7
            pawns.append((p[0], r, c))
            if p[0] == WHITE:
                wfile[c] += 1
                wmin[c] = min(wmin[c], r)
                wmax[c] = max(wmax[c], r)
            else:
                bfile[c] += 1
                bmin[c] = min(bmin[c], r)
                bmax[c] = max(bmax[c], r)

    mg = eg = 0
    for c in range(8):
        if wfile[c] > 1:
            mg += DOUBLED_PAWN[0] * (wfile[c] - 1)
            eg += DOUBLED_PAWN[1] * (wfile[c] - 1)
        if bfile[c] > 1:
            mg -= DOUBLED_PAWN[0] * (bfile[c] - 1)
            eg -= DOUBLED_PAWN[1] * (bfile[c] - 1)

    for color, r, c in pawns:
        lo, hi = max(0, c - 1), min(7, c + 1)
        if color == WHITE:
            if (c == 0 or wfile[c - 1] == 0) and (c == 7 or wfile[c + 1] == 0):
                mg += ISOLATED_PAWN[0]
                eg += ISOLATED_PAWN[1]
            # passed: no black pawn ahead (smaller row) on this or adjacent files
            if all(bmin[f] >= r for f in range(lo, hi + 1)) and wmin[c] == r:
                adv = 7 - r              # row 6 (rank 2) -> 1 ... row 1 (rank 7) -> 6
                mg += PASSED_MG[adv]
                eg += PASSED_EG[adv]
        else:
            if (c == 0 or bfile[c - 1] == 0) and (c == 7 or bfile[c + 1] == 0):
                mg -= ISOLATED_PAWN[0]
                eg -= ISOLATED_PAWN[1]
            if all(wmax[f] <= r for f in range(lo, hi + 1)) and bmax[c] == r:
                adv = r                  # row 1 (rank 7) -> 1 ... row 6 (rank 2) -> 6
                mg -= PASSED_MG[adv]
                eg -= PASSED_EG[adv]
    return mg, eg, wfile, bfile


def _shield(squares, king, color):
    """Number of the 3 files in front of the king without an own pawn nearby."""
    r, c = king >> 3, king & 7
    step = -1 if color == WHITE else 1
    pawn = (color, PAWN)
    missing = 0
    for f in range(max(0, c - 1), min(7, c + 1) + 1):
        r1, r2 = r + step, r + 2 * step
        ok = (0 <= r1 < 8 and squares[r1 * 8 + f] == pawn) or \
             (0 <= r2 < 8 and squares[r2 * 8 + f] == pawn)
        if not ok:
            missing += 1
    return missing


# ── Main evaluation ──────────────────────────────────────────────────────────

def evaluate(board):
    sq = board.squares
    mg, eg = board.mg, board.eg

    pe = _PAWN_CACHE.get(board.pawn_hash)
    if pe is None:
        if len(_PAWN_CACHE) > _PAWN_CACHE_LIMIT:
            _PAWN_CACHE.clear()
        pe = _pawn_structure(sq)
        _PAWN_CACHE[board.pawn_hash] = pe
    pmg, peg, wfile, bfile = pe
    mg += pmg
    eg += peg

    wk, bk = board.king_sq[WHITE], board.king_sq[BLACK]
    zone = {WHITE: KING_ZONE[bk], BLACK: KING_ZONE[wk]}     # zone each side attacks
    bishops = {WHITE: 0, BLACK: 0}
    units = {WHITE: 0, BLACK: 0}
    attackers = {WHITE: 0, BLACK: 0}
    npm = {WHITE: 0, BLACK: 0}                              # non-pawn material (eg values)

    for s in range(64):
        p = sq[s]
        if p == EMPTY:
            continue
        color, pt = p
        if pt == PAWN or pt == KING:
            continue
        npm[color] += EG_VALUE[pt]
        z = zone[color]
        cnt = 0
        hits = 0
        if pt == KNIGHT:
            for t in KNIGHT_TARGETS[s]:
                q = sq[t]
                if q == EMPTY or q[0] != color:
                    cnt += 1
                if t in z:
                    hits += 1
        else:
            rays = BISHOP_RAYS[s] if pt == BISHOP else ROOK_RAYS[s] if pt == ROOK else QUEEN_RAYS[s]
            for ray in rays:
                for t in ray:
                    q = sq[t]
                    if t in z:
                        hits += 1
                    if q == EMPTY:
                        cnt += 1
                    else:
                        if q[0] != color:
                            cnt += 1
                        break
            if pt == BISHOP:
                bishops[color] += 1
            elif pt == ROOK:
                f = s & 7
                own, opp = (wfile, bfile) if color == WHITE else (bfile, wfile)
                if own[f] == 0:
                    if opp[f] == 0:
                        mg += color * ROOK_OPEN_FILE[0]
                        eg += color * ROOK_OPEN_FILE[1]
                    else:
                        mg += color * ROOK_HALF_OPEN[0]
                        eg += color * ROOK_HALF_OPEN[1]
        wm, we, base = MOBILITY[pt]
        mg += color * wm * (cnt - base)
        eg += color * we * (cnt - base)
        if hits:
            units[color] += ATTACK_UNITS[pt] * hits
            attackers[color] += 1

    for color in (WHITE, BLACK):
        if bishops[color] >= 2:
            mg += color * BISHOP_PAIR[0]
            eg += color * BISHOP_PAIR[1]

    # King safety matters while the opponent still has attacking material.
    for color, king in ((WHITE, wk), (BLACK, bk)):
        mg -= color * SHIELD_MISSING * _shield(sq, king, color)
        enemy = -color
        if attackers[enemy] >= 2:
            u = units[enemy]
            mg -= color * min(u * u // 2, 500)

    phase = min(board.phase, MAX_PHASE)
    # int(x / n) rounds toward zero, so White and Black round the same way
    score = int((mg * phase + eg * (MAX_PHASE - phase)) / MAX_PHASE)

    # Endgame helpers
    wpawns, bpawns = sum(wfile), sum(bfile)
    if score > 0 and wpawns == 0 and npm[WHITE] - npm[BLACK] < 400:
        score //= 8                    # e.g. K+B v K, K+R v K+B: hard or impossible to win
    elif score < 0 and bpawns == 0 and npm[BLACK] - npm[WHITE] < 400:
        score = -((-score) // 8)
    if phase <= 6:
        if score > 200 and bpawns == 0:
            score += 10 * CENTER_DIST[bk] + 4 * (14 - _king_distance(wk, bk))
        elif score < -200 and wpawns == 0:
            score -= 10 * CENTER_DIST[wk] + 4 * (14 - _king_distance(wk, bk))

    return score + (TEMPO if board.turn == WHITE else -TEMPO)


def _king_distance(a, b):
    return abs((a >> 3) - (b >> 3)) + abs((a & 7) - (b & 7))
