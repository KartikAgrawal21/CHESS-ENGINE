# =============================================================================
# tt.py — transposition table with a fixed size and a replacement policy
# =============================================================================
#
# The same position is reached through different move orders (transpositions)
# and again on every iteration of iterative deepening. The TT remembers what
# a previous search learned about a position:
#
#   key    : full 64-bit Zobrist hash (to reject index collisions)
#   depth  : remaining depth the result was searched to
#   score  : the score, mate scores stored relative to this node
#   flag   : EXACT  -> score is the true value (alpha < score < beta)
#            LOWER  -> score is a lower bound (a beta cutoff happened)
#            UPPER  -> score is an upper bound (no move raised alpha)
#   move   : best/refutation move, searched first next time
#   age    : search number, so old entries can be overwritten
#
# Size is fixed: index = hash & (n - 1). When two positions want the same
# slot, the replacement policy decides who stays:
#   replace if the slot is empty, holds the same position, is from an older
#   search, or holds a shallower (or equal) search than the new one.
# =============================================================================

EXACT, LOWER, UPPER = 0, 1, 2

MATE = 900_000
MATE_BOUND = MATE - 1_000      # |score| above this means "mate in N"

_BYTES_PER_ENTRY = 120         # rough size of one Python tuple entry


def score_to_tt(score, ply):
    """Mate scores are stored as distance from this node, not from the root."""
    if score >= MATE_BOUND:
        return score + ply
    if score <= -MATE_BOUND:
        return score - ply
    return score


def score_from_tt(score, ply):
    if score >= MATE_BOUND:
        return score - ply
    if score <= -MATE_BOUND:
        return score + ply
    return score


class TranspositionTable:
    def __init__(self, size_mb=32):
        self.resize(size_mb)

    def resize(self, size_mb):
        entries = max(1, int(size_mb * 1024 * 1024 / _BYTES_PER_ENTRY))
        n = 1
        while n * 2 <= entries:
            n *= 2
        self.size = n
        self.mask = n - 1
        self.table = [None] * n
        self.age = 0
        self.probes = 0
        self.hits = 0

    def clear(self):
        self.table = [None] * self.size
        self.age = 0

    def new_search(self):
        self.age = (self.age + 1) & 0xFF
        self.probes = 0
        self.hits = 0

    def probe(self, key):
        """(depth, score, flag, move) for this position, or None."""
        self.probes += 1
        e = self.table[key & self.mask]
        if e is not None and e[0] == key:
            self.hits += 1
            return e
        return None

    def store(self, key, depth, score, flag, move, ply):
        idx = key & self.mask
        old = self.table[idx]
        if old is not None:
            same = old[0] == key
            if not same and old[5] == self.age and old[1] > depth:
                return                      # keep the deeper current entry
            if same and move is None:
                move = old[4]               # keep a known best move
        self.table[idx] = (key, depth, score_to_tt(score, ply), flag, move, self.age)

    def hashfull(self):
        """Permille of the first 1000 slots used by the current search (UCI)."""
        sample = self.table[:1000]
        used = sum(1 for e in sample if e is not None and e[5] == self.age)
        return used * 1000 // max(1, len(sample))
