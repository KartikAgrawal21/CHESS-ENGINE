# CHESS-ENGINE

A chess engine in Python: legal move generation verified by perft, an
alpha-beta search with modern pruning, a tapered evaluation, the UCI
protocol for chess GUIs, and a testing toolkit (benchmarks and engine-vs-engine
matches with Elo statistics) that measures every change.

The project started as a small Python engine (tag
[`v0-baseline`](../../tree/v0-baseline)) and was upgraded in measured steps;
the commit history follows the milestones below.

## Quick start

```
python main.py                 # play against the engine in the terminal
python uci.py                  # UCI engine for a chess GUI
python -m pytest               # correctness tests (~20 s); add -m slow for deep perft
python perft.py 4              # move-generator check from the start position
python bench.py 4              # speed benchmark
```

Requires Python 3.10+ and no third-party packages (pytest only for the tests).

### Using it in a chess GUI

Any UCI GUI works (Cute Chess, Arena, BanksiaGUI, En Croissant, ...). Add a
new engine whose command is your Python interpreter with `uci.py` as the
argument, for example `python C:\path\to\CHESS-ENGINE\uci.py` (on Windows
some GUIs need a one-line `engine.bat` containing that command). UCI options:

| Option | Default | Meaning |
|---|---|---|
| Hash | 32 | transposition table size in MB |
| OwnBook | true | use the built-in opening book |
| PVS, NullMove, LMR, Aspiration, Killers, History | true | search features (switch off for experiments) |

## Features

| Area | What is implemented |
|---|---|
| Board | 64-square mailbox, make/unmake, FEN in/out, incremental Zobrist hash, pawn hash, incremental tapered material + PST, null move |
| Move generation | precomputed attack tables, pin-aware legality, castling/en passant/promotions; perft-verified on 7 reference positions |
| Rules | checkmate, stalemate, threefold repetition, fifty-move rule, insufficient material |
| Search | iterative deepening, negamax alpha-beta, PVS, aspiration windows, null-move pruning, late move reductions, check extension, mate-distance pruning, quiescence search with delta pruning |
| Move ordering | TT move, MVV-LVA captures, killer moves, history heuristic |
| Transposition table | fixed size, depth/age replacement, ply-relative mate scores |
| Evaluation | PeSTO tapered PST, pawn structure (cached), mobility, rook files, bishop pair, king safety, endgame scaling and mop-up |
| Time control | movetime, clock + increment, node limit, infinite + stop |
| Interfaces | terminal game (`main.py`), UCI (`uci.py`) |
| Tooling | pytest suite, perft/divide, bench + profiler, match runner with Elo / LOS / SPRT, wrapper to play the original engine |

## Measured results

| Comparison (this machine, fast time control) | Games | Elo difference (95% CI) |
|---|---|---|
| Final vs original engine (v0), equal time 500 ms/move | 200 | **+619** (+522 … +845) |
| Final vs v0 with 4× time odds for v0 | 100 | **+449** (+349 … +660) |
| New evaluation vs previous evaluation, equal time | 200 | +212 (+162 … +272) |
| PVS + null move + LMR + aspiration vs none | 200 | +72 (+28 … +119) |

| Speed | Original | Now |
|---|---|---|
| Perft, start position | ~77k nodes/s | ~709k nodes/s |
| Search | 1.6k–2.9k nodes/s | ~20k nodes/s |

Correctness: perft matches all 7 reference positions; the original engine's
incremental hash diverged in 50 of 150 random games (promotions and en
passant), the current one in none.

All numbers come from `results/` and were produced with the commands in
[docs/RESULTS.md](docs/RESULTS.md). Elo values are **differences between
versions of this engine** at a fast time control on one machine, not ratings
on any public list.

## Documentation

* [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — how the board, move
  generator, search, transposition table, hashing and evaluation fit together
* [docs/TESTING.md](docs/TESTING.md) — perft, bench and match methodology,
  statistics
* [docs/RESULTS.md](docs/RESULTS.md) — every benchmark and match result with
  the command that produced it

## Project layout

```
board.py            game state, make/unmake, FEN, hashing, draw rules
board_constants.py  piece / colour / square constants
movegen.py          move generation, attacks, pins, legality
evaluation.py       static evaluation
pst.py              tapered material + piece-square tables
engine.py           search
tt.py               transposition table
zobrist.py          hash keys
opening_book.py     position-keyed opening book
notation.py         SAN / UCI move text
uci.py              UCI protocol
main.py             terminal game
perft.py, bench.py  correctness and speed tools
tools/              match runner, legacy-engine wrapper, opening suite
tests/              pytest suite
docs/, results/     documentation and raw measurement output
```
