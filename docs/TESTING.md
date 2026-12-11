# Testing methodology

This project changes the engine only with evidence. There are three layers of
evidence, from fastest to most expensive.

## 1. Correctness tests (`pytest`)

```
python -m pytest            # fast suite, ~20 s
python -m pytest -m slow    # deep perft, ~15 s more
```

| File | What it proves |
|---|---|
| `tests/test_perft.py` | Move generation matches published perft counts for 7 reference positions (start position, Kiwipete, positions 3-6 from the Chess Programming Wiki, mirrored position 4). Covers castling, en passant, promotions, pins, checks. |
| `tests/test_board.py` | FEN round trip, incremental Zobrist hash equals a from-scratch hash after every move of random games, make/unmake restores the exact state, null move, castling rights, en passant, checkmate, stalemate, repetition, fifty-move clock, insufficient material. |
| `tests/test_movegen.py` | Captures-only generation equals the filtered full generation; pin detection; en-passant discovered check. |
| `tests/test_eval.py` | Evaluation is colour-symmetric (mirrored position gives the negated score), incremental material/PST sums equal a full recompute, sanity of individual terms. |
| `tests/test_search.py` | Finds mates, respects time limits, `stop` works, repetition is a draw, TT replacement and mate-score handling, every search feature can be toggled. |
| `tests/test_uci.py` | UCI command handling, plus the match statistics (Elo, LOS, SPRT). |

**Perft** = number of leaf nodes of the legal move tree at a fixed depth. It
only tests the move generator, but it tests it completely: one missing or
extra move anywhere changes the count. `python perft.py 3 --divide` prints the
count per root move, which narrows a wrong total down to one branch.

## 2. Bench (speed and behaviour signature)

```
python bench.py 4              # nodes, time, nps, TT hit rate
python bench.py 4 --profile    # where the time goes (cProfile)
```

The bench searches 8 fixed positions to a fixed depth. The **node count is
deterministic**:

* a pure speed optimisation must leave it unchanged (same tree, faster);
* if it changes, the search now behaves differently, and the change has to
  be judged by playing games, not by speed.

Speed numbers depend on the machine and on background load; compare only
runs made on the same machine at the same time.

## 3. Matches (playing strength)

```
python tools/match.py --engine-a "python uci.py" --engine-b "python .wt/old/uci.py" \
    --games 200 --movetime 200 --concurrency 12 --pgn games.pgn
```

* **Openings.** `tools/openings.txt` holds 80 positions taken from the book
  lines at plies 6, 8 and 10. Each match cycles through them.
* **Colour balance.** Every opening is played twice, once with each engine as
  White ("game pairs"). An opening that favours White cannot bias the result.
* **Time control.** `--movetime` (fixed time per move), `--tc base+inc`
  (clock), or `--nodes` (fixed node budget: equal *work*, which isolates the
  quality of a change from its speed cost). The harness reports how much time
  each side actually used.
* **Adjudication.** The harness's own perft-verified board decides mate,
  stalemate, threefold repetition, fifty-move rule, insufficient material,
  and calls a draw after `--max-plies` (default 300).
* **Comparing versions.** Check out an older commit as a worktree
  (`git worktree add .wt/old <commit>`) and pass its `uci.py` as the other
  engine. The original engine is available through
  `tools/legacy_uci.py` (`git worktree add .baseline v0-baseline`).
* **Ablation.** Search features are UCI options (`--option-b LMR=false`), so
  "engine with feature" vs "engine without feature" isolates one feature.

### Statistics

For engine A with W wins, D draws, L losses in N games:

* score `s = (W + D/2) / N`
* Elo difference `= -400 * log10(1/s - 1)` (logistic model)
* per-game variance `var = (W(1-s)^2 + D(1/2-s)^2 + L s^2) / N`;
  95% interval: map `s ± 1.96 * sqrt(var / N)` through the same formula
* LOS (likelihood of superiority) `= Φ((W - L) / sqrt(W + L))`: the
  probability that A is really stronger, ignoring draws
* **SPRT** (`--sprt 0 10`): tests H0 "Elo = 0" against H1 "Elo = 10" and stops
  as soon as the log-likelihood ratio leaves `[ln(β/(1-α)), ln((1-β)/α)]`
  (±2.94 for α = β = 0.05). It needs far fewer games than a fixed-size
  match when the difference is large, and it controls both error rates.

### What these numbers are not

* An Elo *difference* between two versions of this engine under one time
  control on one machine. It is **not** a rating on any public list (CCRL,
  FIDE, Lichess); getting one needs games against rated engines.
* Small samples are noisy: with 200 games the 95% interval is roughly
  ±40-50 Elo. A result whose interval includes 0 is "not shown", not "no
  effect".
* Fast time controls (0.2 s/move, a few plies of search) can hide or
  exaggerate effects that appear at longer time controls.
