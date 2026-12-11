#!/usr/bin/env python3
# =============================================================================
# main.py — Command-line chess game loop
# =============================================================================

import sys
import time
from board  import Board, WHITE, BLACK, PIECE_SYMBOLS
from movegen import legal_moves, is_checkmate, is_stalemate, is_in_check
from engine import Engine
from notation import parse_move, format_move

BANNER = r"""
 ██████╗██╗  ██╗███████╗███████╗███████╗    ██████╗  ██████╗ ████████╗
██╔════╝██║  ██║██╔════╝██╔════╝██╔════╝    ██╔══██╗██╔═══██╗╚══██╔══╝
██║     ███████║█████╗  ███████╗███████╗    ██████╔╝██║   ██║   ██║   
██║     ██╔══██║██╔══╝  ╚════██║╚════██║    ██╔══██╗██║   ██║   ██║   
╚██████╗██║  ██║███████╗███████║███████║    ██████╔╝╚██████╔╝   ██║   
 ╚═════╝╚═╝  ╚═╝╚══════╝╚══════╝╚══════╝    ╚═════╝  ╚═════╝    ╚═╝   
"""

LEVEL_MOVETIME = {"1": 500, "2": 1000, "3": 3000, "4": 10000}   # milliseconds

HELP_TEXT = """
Commands:
  <move>     — Enter a move (e.g. e2e4, Nf3, O-O, e7e8q)
  flip       — Flip board orientation
  undo       — Take back your last move (and bot's reply)
  moves      — Show all legal moves
  hint       — Get a suggested move
  quit/exit  — Exit the game
  help       — Show this message
"""


def print_banner():
    print(BANNER)
    print("  A Python Chess Engine  |  Type 'help' for commands\n")


def game_over_message(board: Board) -> str | None:
    color = board.turn
    if is_checkmate(board, color):
        winner = "Black" if color == WHITE else "White"
        return f"  ♛  Checkmate! {winner} wins!"
    if is_stalemate(board, color):
        return "  ½  Stalemate — draw!"
    if board.halfmove >= 100:
        return "  ½  Draw by 50-move rule!"
    if board.repetition_count() >= 2:
        return "  ½  Draw by threefold repetition!"
    if board.is_insufficient_material():
        return "  ½  Draw by insufficient material!"
    return None


def display_moves(board: Board):
    moves = legal_moves(board)
    formatted = sorted(set(
        f"{Board.name(m[0])}{Board.name(m[1])}"
        for m in moves
    ))
    print(f"\n  {len(moves)} legal moves:")
    for i, m in enumerate(formatted, 1):
        print(f"  {m}", end="\n" if i % 8 == 0 else "  ")
    print()


def play():
    # Windows consoles/pipes may default to cp1252, which cannot print the board.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    print_banner()

    # Choose thinking time (levels are not calibrated to any rating)
    print("  Level (thinking time per move):")
    print("  1 = 0.5 s   2 = 1 s   3 = 3 s   4 = 10 s")
    while True:
        d = input("  Choose [1-4, default 2]: ").strip() or "2"
        if d in ("1", "2", "3", "4"):
            movetime = LEVEL_MOVETIME[d]
            break
        print("  Please enter 1, 2, 3, or 4.")

    # Choose side
    print("\n  Play as:")
    print("  w = White (you move first)   b = Black (bot moves first)")
    while True:
        side = input("  Choose [w/b, default w]: ").strip().lower() or "w"
        if side in ("w", "b"):
            break
        print("  Please enter w or b.")

    player_color = WHITE if side == "w" else BLACK
    board  = Board()
    engine = Engine(depth=None)
    move_history = []   # list of (san_notation, from, to)

    print(f"\n  You play as {'White' if player_color == WHITE else 'Black'}")
    print(f"  Engine time per move: {movetime / 1000:g} s  |  {HELP_TEXT}")

    while True:
        board.display()

        # Game over check
        msg = game_over_message(board)
        if msg:
            print(f"\n{msg}\n")
            if move_history:
                print("  Move history:")
                for i, (san, _, _) in enumerate(move_history):
                    if i % 2 == 0:
                        print(f"  {i//2 + 1}. {san}", end="  ")
                    else:
                        print(san)
                print()
            break

        # Check notification
        if is_in_check(board, board.turn):
            checker = "You are" if board.turn == player_color else "Bot is"
            print(f"  ⚠  {checker} in check!\n")

        # ── Bot's turn ───────────────────────────────────────────────────────
        if board.turn != player_color:
            print("  Bot is thinking...", end="", flush=True)
            t0   = time.time()
            move = engine.find_best_move(board, movetime=movetime)
            dt   = time.time() - t0

            if move is None:
                print("\n  Bot has no moves.")
                break

            board_copy_for_notation = board.copy()
            board.make_move(move)
            san = format_move(board_copy_for_notation, move, board)
            move_history.append((san, move[0], move[1]))

            print(f"\r  Bot plays: {san:<12} ({dt:.2f}s | {engine.get_stats()})")
            continue

        # ── Player's turn ────────────────────────────────────────────────────
        raw = input("  Your move: ").strip()
        if not raw:
            continue

        cmd = raw.lower()

        if cmd in ("quit", "exit", "q"):
            print("  Thanks for playing! Goodbye.\n")
            break

        if cmd == "help":
            print(HELP_TEXT)
            continue

        if cmd == "moves":
            display_moves(board)
            continue

        if cmd == "flip":
            # Not applicable without GUI, just acknowledge
            print("  (Board flip is only visual; no GUI in this version.)\n")
            continue

        if cmd == "undo":
            if len(move_history) < 2:
                print("  Nothing to undo.\n")
                continue
            board.unmake_move()  # undo bot's move
            board.unmake_move()  # undo player's move
            move_history = move_history[:-2]
            print("  Last two moves undone.\n")
            continue

        if cmd == "hint":
            print("  Thinking of a hint...", end="", flush=True)
            hint = engine.find_best_move(board, movetime=movetime)
            if hint:
                board_snap = board.copy()
                board.make_move(hint)
                san = format_move(board_snap, hint, board)
                board.unmake_move()
                print(f"\r  Hint: {san}\n")
            else:
                print("\r  No moves available.\n")
            continue

        # Parse and apply player move
        move = parse_move(raw, board)
        if move is None:
            print(f"  ✗  '{raw}' is not a legal move. Type 'moves' to see all legal moves.\n")
            continue

        board_snap = board.copy()
        board.make_move(move)
        san = format_move(board_snap, move, board)
        move_history.append((san, move[0], move[1]))
        print(f"  You played: {san}\n")


if __name__ == "__main__":
    play()
