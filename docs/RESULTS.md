# Measured results

Machine: Windows 11 laptop, 16 logical cores, Python 3.13. Matches ran 12
games in parallel. Raw output of every run is in `results/`. Elo numbers are
differences between versions of this engine under the stated conditions,
**not** ratings on any public list.

Methodology: [TESTING.md](TESTING.md). Unless stated otherwise matches use the
80 openings of `tools/openings.txt`, each played with both colours.

## 0. Memory

UCI process working set (Windows), default 32 MB hash: 17 MB idle, 21 MB after
a 10 s search; with `Hash` = 256: 32 MB idle, 36 MB after. The table is a
preallocated list of pointers and entries are created as the search stores
them, so it stays small at this engine's speed.

## 1. Correctness

| Check | Result |
|---|---|
| Perft, 7 reference positions (deepest: Kiwipete depth 4 = 4,085,603; position 5 depth 4 = 2,103,487; position 3 depth 5 = 674,624) | all match |
| Original engine (v0): incremental hash vs full hash, 150 random games | 50 games diverged (47 promotions, 3 en passant) |
| Current engine: same test (in `tests/test_board.py`) | 0 divergences |
| pytest | 135 fast tests + 6 slow perft tests pass |

## 2. Speed

Same machine, measured at each milestone.

| Measurement | Before | After |
|---|---|---|
| Perft, start position depth 4 (M2) | 77,282 nodes/s | 709,406 nodes/s |
| Perft, Kiwipete depth 3 (M2) | 84,639 nodes/s | 740,766 nodes/s |
| v0 search, start position depth 4 (only the move generator changed, M2) | 3.9 s | 0.9 s |
| `evaluate()` on Kiwipete (M5) | 218 µs | 28 µs |
| Bench depth 3 (M5) | 6,540 nodes/s | 20,248 nodes/s |
| Bench depth 5 nodes, all pruning off → on (M6) | 998,610 | 138,715 |

Original engine as audited: 1.6k–2.9k search nodes/s, ~50k perft nodes/s.

Current profile of the search (`results/m6_profile_depth4.txt`):
`evaluate` ≈ 45% of the time, move generation + legality ≈ 20%,
make/unmake ≈ 13%.

## 3. Evaluation (M5 vs M4), 200 games each

```
python tools/match.py --engine-a "python uci.py" --engine-b "python .wt/m4/uci.py" \
    --games 200 --movetime 200 --concurrency 12          # or --nodes 3000
```

| Condition | W / D / L | Elo | 95% CI |
|---|---|---|---|
| Equal time, 200 ms/move | +146 =17 −37 | **+212** | +162 … +272 |
| Equal nodes, 3000/move | +96 =26 −78 | +31 | −13 … +77 |

Reading: most of the gain is speed (2.4× less time per move at the same node
count); the gain in evaluation quality alone is probably positive but not
established at 200 games.

## 4. Search features (M6), 200 games each, 200 ms/move

Cumulative ablation: each row adds one feature to the previous row.

```
python tools/match.py --engine-a "python uci.py" --engine-b "python uci.py" \
    --option-a PVS=true ... --option-b ... --games 200 --movetime 200
```

| Match | W / D / L | Elo | 95% CI |
|---|---|---|---|
| PVS vs none | +81 =29 −90 | −16 | −61 … +29 |
| + Null move vs PVS | +84 =28 −88 | −7 | −52 … +38 |
| + LMR vs PVS + null move | +104 =28 −68 | **+63** | +19 … +110 |
| + Aspiration vs PVS + null move + LMR | +88 =35 −77 | +19 | −25 … +64 |
| All four vs none | +104 =33 −63 | **+72** | +28 … +119 |
| All four vs LMR alone | +101 =39 −60 | **+72** | +29 … +118 |

Bench nodes at depth 5 (same 8 positions): none 998,610 · PVS 699,454 ·
+null move 554,522 · +LMR 131,572 · +aspiration 138,715.

Reading: alone, PVS and null move show no gain at this time control, but the
combination beats LMR alone by +72. They interact: PVS produces null-window
(non-PV) nodes, which is where the TT may cut off and null-move pruning is
allowed, and LMR's reduced searches are null-window searches. All four are on
by default. Known cost: LMR finds the quiet queen sacrifice of WAC.001 at
depth 5 instead of 3 (see `tests/test_search.py`).

### Longer time control check

All four features (the defaults) vs all four off, 100 games, **1000 ms/move**:
+58 =22 −20, **+139 Elo (95% CI +79 … +208)**. The benefit grows with search
time (+72 at 200 ms). The log contains a few moves of ~32 s that hit both
engines at the same moment: a pause of the whole machine, not an engine
problem; the engines time themselves, so results are not affected, but the
"average time per move" in that file is inflated.

```
python tools/match.py --engine-a "python uci.py" --engine-b "python uci.py" \
    --option-b PVS=false --option-b NullMove=false --option-b LMR=false \
    --option-b Aspiration=false --games 100 --movetime 1000 --concurrency 12
```

## 5. Final engine vs the original engine (v0-baseline)

```
git worktree add .baseline v0-baseline
python tools/match.py --engine-a "python uci.py"     --engine-b "python tools/legacy_uci.py .baseline" --games 200 --movetime 500
```

| Condition | W / D / L | Elo | 95% CI | Time actually used |
|---|---|---|---|---|
| Equal time, 500 ms/move (200 games) | +192 =5 −3 | **+619** | +522 … +845 | final 0.39 s, v0 0.35 s per move |
| v0 gets 4× the time: final 250 ms, v0 1000 ms (100 games) | +92 =2 −6 | **+449** | +349 … +660 | final 0.20 s, v0 0.68 s per move |

The v0 wrapper adds only time control to the original code, and the original
search cannot stop mid-iteration, so it uses less of its budget than it is
given; the table shows the time each side actually used. Even with more than
3× the actual thinking time, v0 scores 7%. With scores this lopsided the
Elo estimate is imprecise (wide interval), but the direction is not in doubt.
PGN of the equal-time match: `results/final_vs_v0.pgn`.
