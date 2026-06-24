
from board import Board

def _sq(name: str) -> int:
    col = "abcdefgh".index(name[0])
    row = 8 - int(name[1])
    return row * 8 + col

def _line(*moves):
    """Convert list of 'e2e4'-style strings to (from, to) pairs."""
    return [(_sq(m[:2]), _sq(m[2:4])) for m in moves]


# Each entry: list of (from_sq, to_sq) — no promotions in openings
BOOK_LINES = [

    # ── 1. e4 openings ───────────────────────────────────────────────────────

    # Ruy Lopez (main line)
    _line("e2e4","e7e5","g1f3","b8c6","f1b5","a7a6","b5a4","g8f6","e1g1","f8e7","f1e1","b7b5","a4b3","d7d6","c2c3","e8g8"),
    # Ruy Lopez (Berlin)
    _line("e2e4","e7e5","g1f3","b8c6","f1b5","g8f6","e1g1","f6e4","d1e2","e4d6","f3e5","f8e7","b5f1","e7f6"),
    # Italian / Giuoco Piano
    _line("e2e4","e7e5","g1f3","b8c6","f1c4","f8c5","c2c3","g8f6","d2d4","e5d4","c3d4","c5b4","c1d2","b4d2","b1d2"),
    # Italian (Two Knights)
    _line("e2e4","e7e5","g1f3","b8c6","f1c4","g8f6","d2d3","f8e7","e1g1","e8g8","c2c3","d7d6"),
    # Scotch Game
    _line("e2e4","e7e5","g1f3","b8c6","d2d4","e5d4","f3d4","g8f6","d4c6","b7c6","e4e5","d8e7","d1e2","f6d5","c2c4"),
    # King's Gambit
    _line("e2e4","e7e5","f2f4","e5f4","g1f3","d7d5","e4d5","g8f6","f1b5","c8d7"),
    # Sicilian Najdorf
    _line("e2e4","c7c5","g1f3","d7d6","d2d4","c5d4","f3d4","g8f6","b1c3","a7a5","c1g5","e7e6","f2f4","d8b6"),
    # Sicilian Dragon
    _line("e2e4","c7c5","g1f3","d7d6","d2d4","c5d4","f3d4","g8f6","b1c3","g7g6","c1e3","f8g7","f2f3","e8g8","d1d2","b8c6"),
    # Sicilian Scheveningen
    _line("e2e4","c7c5","g1f3","d7d6","d2d4","c5d4","f3d4","g8f6","b1c3","e7e6","f1e2","a7a6","e1g1","d8c7"),
    # Sicilian Kan
    _line("e2e4","c7c5","g1f3","e7e6","d2d4","c5d4","f3d4","a7a6","b1c3","d8c7","g2g3","b8c6","f1g2"),
    # French Defence (Advance)
    _line("e2e4","e7e6","d2d4","d7d5","e4e5","c7c5","c2c3","b8c6","g1f3","d8b6","a2a3","c5c4","g2g3"),
    # French (Tarrasch)
    _line("e2e4","e7e6","d2d4","d7d5","b1d2","g8f6","e4e5","f6d7","f1d3","c7c5","c2c3","b8c6","g1e2","d8b6"),
    # Caro-Kann (Classical)
    _line("e2e4","c7c6","d2d4","d7d5","b1c3","d5e4","c3e4","b8d7","g1f3","g8f6","e4f6","d7f6","h2h3","c8f5"),
    # Caro-Kann (Advance)
    _line("e2e4","c7c6","d2d4","d7d5","e4e5","c8f5","g1f3","e7e6","f1e2","c6c5","e1g1","b8c6"),
    # Pirc Defence
    _line("e2e4","d7d6","d2d4","g8f6","b1c3","g7g6","c1g5","f8g7","d1d2","e8g8","e1c1","c7c6"),

    # ── 1. d4 openings ───────────────────────────────────────────────────────

    # Queen's Gambit Declined (main)
    _line("d2d4","d7d5","c2c4","e7e6","b1c3","g8f6","c1g5","f8e7","e2e3","e8g8","g1f3","h7h6","g5h4","b7b6"),
    # Queen's Gambit Accepted
    _line("d2d4","d7d5","c2c4","d5c4","g1f3","g8f6","e2e3","e7e6","f1c4","c7c5","e1g1","a7a6"),
    # Slav Defence
    _line("d2d4","d7d5","c2c4","c7c6","g1f3","g8f6","b1c3","d5c4","a2a4","c8f5","e2e3","e7e6","f1c4"),
    # King's Indian Defence
    _line("d2d4","g8f6","c2c4","g7g6","b1c3","f8g7","e2e4","d7d6","g1f3","e8g8","f1e2","e7e5","e1g1","b8c6","d4d5"),
    # Nimzo-Indian Defence
    _line("d2d4","g8f6","c2c4","e7e6","b1c3","f8b4","e2e3","e8g8","f1d3","d7d5","g1f3","c7c5","e1g1","d5c4","d3c4"),
    # Queen's Indian Defence
    _line("d2d4","g8f6","c2c4","e7e6","g1f3","b7b6","g2g3","c8b7","f1g2","f8e7","e1g1","e8g8","b1c3","d7d5"),
    # Grünfeld Defence
    _line("d2d4","g8f6","c2c4","g7g6","b1c3","d7d5","c4d5","f6d5","e2e4","d5c3","b2c3","f8g7","f1c4","c7c5"),
    # English Opening
    _line("c2c4","e7e5","b1c3","g8f6","g1f3","b8c6","g2g3","f8b4","f1g2","e8g8","e1g1","e5e4","f3e1","b4c3"),
    # London System
    _line("d2d4","d7d5","g1f3","g8f6","c1f4","e7e6","e2e3","f8d6","f4d6","d8d6","f1d3","e8g8","b1d2","b8d7","c2c3"),
    # Catalan Opening
    _line("d2d4","g8f6","c2c4","e7e6","g2g3","d7d5","f1g2","f8e7","g1f3","e8g8","e1g1","d5c4","d1a4","a7a6"),

    # ── Flank / irregular ────────────────────────────────────────────────────

    # Reti Opening
    _line("g1f3","d7d5","c2c4","d5d4","b2b4","c7c5","b4c5","b8c6","g2g3","g8f6","f1g2","e7e5","e1g1"),
    # Bird's Opening
    _line("f2f4","d7d5","g1f3","g8f6","e2e3","g7g6","f1e2","f8g7","e1g1","e8g8","d2d3","c7c5"),
    # King's Indian Attack
    _line("g1f3","d7d5","g2g3","g8f6","f1g2","e7e6","e1g1","f8e7","d2d3","e8g8","b1d2","c7c5","e2e4"),
]


class OpeningBook:
    """
    Looks up the current game move sequence in the book.
    If a match is found, returns the next book move (from_sq, to_sq, None).
    """

    def __init__(self):
        # Build prefix map: tuple_of_moves_so_far → list_of_next_moves
        self._table: dict[tuple, list] = {}
        for line in BOOK_LINES:
            for i in range(len(line)):
                prefix = tuple(line[:i])
                nxt    = line[i]
                if prefix not in self._table:
                    self._table[prefix] = []
                if nxt not in self._table[prefix]:
                    self._table[prefix].append(nxt)

    def lookup(self, game_moves: list) -> tuple | None:
        """
        game_moves: list of (from_sq, to_sq) pairs played so far.
        Returns (from_sq, to_sq, None) or None if out of book.
        """
        import random
        key = tuple((m[0], m[1]) for m in game_moves)
        candidates = self._table.get(key, [])
        if candidates:
            from_sq, to_sq = random.choice(candidates)
            return (from_sq, to_sq, None)
        return None

    def in_book(self, game_moves: list) -> bool:
        key = tuple((m[0], m[1]) for m in game_moves)
        return key in self._table
