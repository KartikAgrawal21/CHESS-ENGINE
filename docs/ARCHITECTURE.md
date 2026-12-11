# Architecture

```
            ┌──────────────┐      ┌──────────────┐      ┌────────────────────┐
  human ───►│   main.py    │      │    uci.py    │◄────►│ GUI / tools/match  │
            │  (CLI game)  │      │ (UCI thread) │      └────────────────────┘
            └──────┬───────┘      └──────┬───────┘
                   └──────────┬──────────┘
                              ▼
                     ┌──────────────────┐   probe/store   ┌──────────┐
                     │    engine.py     │◄───────────────►│  tt.py   │
                     │ iterative deep.  │                 └──────────┘
                     │ alpha-beta, qs   │   lookup        ┌─────────────────┐
                     │ move ordering    │◄───────────────►│ opening_book.py │
                     │ time control     │                 └─────────────────┘
                     └───┬──────────┬───┘
            generate /   │          │ evaluate
            legality     ▼          ▼
               ┌──────────────┐  ┌───────────────┐
               │  movegen.py  │  │ evaluation.py │──► pawn cache
               │ tables, pins │  │ tapered terms │
               └──────┬───────┘  └──────┬────────┘
                      ▼                 ▼
               ┌───────────────────────────────┐
               │           board.py            │  zobrist.py (keys)
               │ squares, make/unmake, hash,   │  pst.py (tapered PST)
               │ incremental mg/eg/phase       │  board_constants.py
               └───────────────────────────────┘
```

## Position representation (`board.py`)

* `squares`: a list of 64 entries, index 0 = a8 ... 63 = h1 (row-major from
  White's side). An entry is `EMPTY` (0) or a tuple `(color, piece_type)`.
  White = +1, Black = -1, which makes negamax's sign flip a multiplication.
* A move is `(from_sq, to_sq, promotion_or_None)`.
* State: side to move, castling rights as a 4-bit mask, en-passant square
  (only stored when a capture there is pseudo-legally possible, so positions
  that cannot differ do not hash differently), halfmove clock, fullmove
  number, king squares.
* **Make/unmake** instead of copying: `make_move` pushes everything it
  overwrites onto `history` and `unmake_move` pops it. Null moves (passing
  the turn) are supported for null-move pruning.
* The board owns all incremental state, so callers cannot forget to update
  it:
  * `hash` — Zobrist hash (64-bit), plus `hash_history` for repetitions;
  * `pawn_hash` — hash of the pawns alone (key of the pawn-structure cache);
  * `mg`, `eg`, `phase` — running sums of tapered material + piece-square
    values.

Why not bitboards? A bitboard engine represents each piece set as a 64-bit
integer and generates moves with shifts and masks. Its advantage comes from
CPU instructions doing 64 squares at once; in Python every `&`, `<<` or
popcount is an interpreted operation on an arbitrary-precision integer, so
most of the advantage disappears. The search profile
(`results/m6_profile_depth4.txt`) puts about 45% of the time in `evaluate`
(mostly the per-piece mobility loop), about 20% in move generation plus the
legality filter, and about 13% in make/unmake. No single routine dominates
enough that rewriting the board representation in Python would pay for
itself. The measured plan is: keep the mailbox in Python; if more speed is
needed, port the core to C++ (where bitboards are the natural choice) and use
this Python engine's perft/bench/match tools to verify the port.

## Move generation (`movegen.py`)

1. **Tables**, built once: knight and king target lists per square, rook and
   bishop rays (ordered outward), pawn attack squares per colour.
2. **Pseudo-legal moves**: piece rules only (`generate_moves`). With
   `captures_only=True` it returns captures, en passant and queen
   promotions, which is what quiescence needs.
3. **Legality** (`filter_legal`): compute the side's pinned pieces once. If
   the side is not in check, a move is legal unless it is a king move, a move
   by a pinned piece, or en passant; only those are verified with
   make → `is_square_attacked(king)` → unmake.
4. Castling checks rights, empty squares, and that the king does not start,
   pass through or land on an attacked square.

Correctness is verified by perft on 7 reference positions.

## Search (`engine.py`)

```
search():  book move?  →  for depth 1, 2, ...:  root search (aspiration window)
                                               → report info, check time
alpha_beta(depth, α, β, ply):
    draw by repetition / fifty moves; mate-distance pruning
    in check → depth += 1                                  (check extension)
    depth == 0 → quiescence
    TT probe: cutoff at non-PV nodes if deep enough; else remember TT move
    null-move pruning                                      [NullMove]
    moves = legal moves, ordered: TT move > captures (MVV-LVA) and queen
            promotions > killer 1 > killer 2 > history score
    for each move:
        first move: full window
        later moves: reduced depth if late & quiet          [LMR]
                     null window (α, α+1), re-search on fail high  [PVS]
        β cutoff → update killers and history for quiet moves
    store (depth, score, bound, best move) in the TT
quiescence(α, β): stand pat = static eval; search captures (delta pruning);
                  at the first q-ply, a side in check searches all evasions
```

* Scores are centipawns for the side to move. Mate = `MATE - ply`.
* Time: `movetime`, or clock time `remaining / movestogo(30) + 3/4 inc`
  (capped at 25% of the clock). The hard limit aborts the search via an
  exception (checked every 1024 nodes); the soft limit stops iterative
  deepening between iterations. Depth 1 always completes.
* The search runs in a thread under UCI; `stop` sets an event the search
  checks.
* Every feature in brackets is a UCI option; see `docs/RESULTS.md` for the
  measured effect of each one and the defaults chosen from those
  measurements.

## Transposition table (`tt.py`)

* Fixed size (`Hash` option, MB); slot = `hash & (size - 1)`; the full key is
  stored to detect collisions.
* Entry: key, depth, score, bound (EXACT / LOWER / UPPER), best move, age.
* Replacement: overwrite unless the slot holds a *different* position from
  the *current* search that was searched *deeper*. Storing without a best
  move keeps the old one.
* Mate scores are stored relative to the node (`score ± ply`) and converted
  back on probe, because "mate in 3 from the root" is "mate in 1" two plies
  later.

## Zobrist hashing (`zobrist.py`)

Random 64-bit keys for each (piece, square), side to move, castling mask and
en-passant file. The position hash is the XOR of the keys of everything
present; `make_move` XORs out what leaves and XORs in what arrives (O(1)).
Tests compare the incremental hash with a from-scratch hash after every move
of random games.

## Evaluation (`evaluation.py`, `pst.py`)

Tapered: each term has a middlegame and an endgame value, blended by phase
(N = B = 1, R = 2, Q = 4; 24 = all pieces). Terms: PeSTO material and
piece-square tables (incremental), pawn structure (doubled, isolated, passed
by rank; cached by pawn hash), mobility, rooks on open/half-open files,
bishop pair, king pawn shield and attackers near the king, scaling of
pawnless low-material advantages, mop-up in won endgames, tempo.

## Opening book (`opening_book.py`)

28 named lines replayed at start-up into a table `position hash → moves`, so
it works after transpositions and from any position a GUI sends. Disabled
during matches (openings come from `tools/openings.txt`).

## Tools

| File | Purpose |
|---|---|
| `perft.py` | perft / divide |
| `bench.py` | fixed-depth benchmark: node signature, nps, profile |
| `tools/match.py` | engine-vs-engine matches with statistics |
| `tools/legacy_uci.py` | runs the original v0 engine over UCI |
| `tools/make_openings.py` | regenerates `tools/openings.txt` |
