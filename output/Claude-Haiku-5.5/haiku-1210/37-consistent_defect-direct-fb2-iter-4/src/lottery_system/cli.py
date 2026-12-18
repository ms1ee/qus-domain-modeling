"""Command-line interaction for the lottery process."""
from __future__ import annotations

import queue
import sys
import threading

from lottery_system.models import (
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    normalize,
    same_name,
    sort_prizes_by_level,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

ROUND_INTERVAL = 0.8  # seconds between draws; commands can be typed during this window


class InputReader:
    """Reads stdin on a background thread so commands can be polled during a draw."""

    def __init__(self) -> None:
        self._queue: queue.Queue = queue.Queue()
        self._thread = threading.Thread(target=self._pump, daemon=True)
        self._thread.start()

    def _pump(self) -> None:
        while True:
            line = sys.stdin.readline()
            if line == "":
                self._queue.put(None)
                break
            self._queue.put(line.rstrip("\n"))

    def read(self, prompt: str = "") -> str:
        if prompt:
            print(prompt, end="", flush=True)
        item = self._queue.get()
        if item is None:
            raise EOFError
        return item.strip()

    def poll(self, timeout: float) -> str | None:
        """Return a lower-cased command, '' for an empty line, or None on timeout."""
        try:
            item = self._queue.get(timeout=timeout)
        except queue.Empty:
            return None
        if item is None:
            raise EOFError
        return item.strip().lower()


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def banner() -> None:
    print("=" * 60)
    print("  Company Team Building - Smart Lottery System")
    print("=" * 60)


def choose_user_list(reader: InputReader, lm: ListManager) -> list[User]:
    while True:
        print("\nParticipant list:")
        print("  1. Built-in default team building list")
        print("  2. Upload custom txt list (each line: Name,Department Group)")
        choice = reader.read("Select [1/2]: ")
        if choice == "1":
            users, errors = lm.load_default_list()
            for err in errors:
                print(err)
            print(f"Loaded {len(users)} participants from the default list.")
            return users
        if choice == "2":
            path = reader.read("Enter txt file path: ")
            users, errors = lm.load_custom_list(path)
            if not errors:
                print(f"Loaded {len(users)} valid participants.")
                return users
            print("Validation problems found:")
            for err in errors:
                print(f"  - {err}")
            if not users:
                print("No valid records remain. Upload terminated.")
                continue
            print(f"{len(users)} valid records available.")
            while True:
                action = reader.read(
                    "Type 'remove' to discard invalid data and continue, "
                    "or 'terminate' to abort upload: "
                ).lower()
                if action == "remove":
                    print(f"Invalid data removed. Loaded {len(users)} valid participants.")
                    return users
                if action == "terminate":
                    print("Upload terminated.")
                    break
                print("Please type 'remove' or 'terminate'.")
        else:
            print("Invalid selection.")


def show_groups(users: list[User], lm: ListManager) -> list[str]:
    info = lm.get_group_info(users)
    print(f"\nValid department groups ({len(info)}):")
    for idx, (dept, count) in enumerate(info.items(), start=1):
        print(f"  {idx}. {dept}: {count} people")
    return list(info.keys())


def parse_groups(raw: str, groups: list[str]) -> list[str]:
    result: list[str] = []
    for token in raw.split(","):
        token = token.strip()
        if not token:
            continue
        if token.isdigit() and 1 <= int(token) <= len(groups):
            result.append(groups[int(token) - 1])
            continue
        if not any(same_name(token, g) for g in groups):
            print(f"  Warning: group '{token}' is not in the current participant list.")
        result.append(token)
    return result


def read_positive_int(reader: InputReader, prompt: str) -> int:
    while True:
        raw = reader.read(prompt)
        if raw.isdigit() and int(raw) >= 1:
            return int(raw)
        print("Please enter a positive whole number.")


def add_prize_interactive(reader: InputReader, pm: PrizeManager, groups: list[str]) -> None:
    name = reader.read("Prize name: ")
    quantity = read_positive_int(reader, "Quantity: ")
    raw_groups = reader.read(
        "Avoidance groups (numbers or names, comma-separated, blank for none): "
    )
    avoid = parse_groups(raw_groups, groups)
    drawer = reader.read("Associated lottery person (blank for none): ") or None
    try:
        pm.add_prize(name, quantity, avoid, drawer)
        print(f"Prize '{name.strip()}' added.")
    except ValueError as exc:
        print(f"Error: {exc}")


def configure_prizes(reader: InputReader, pm: PrizeManager, groups: list[str]) -> None:
    if reader.read("Load preset prizes? [y/n]: ").lower().startswith("y"):
        for err in pm.load_default_prizes():
            print(err)
        print("Preset prizes loaded.")
    while True:
        if pm.get_prizes() and not reader.read("Add another prize? [y/n]: ").lower().startswith("y"):
            break
        add_prize_interactive(reader, pm, groups)


def show_prizes(prizes: list[Prize]) -> None:
    print("\nCurrent lottery sequence:")
    for idx, prize in enumerate(prizes, start=1):
        print(f"  {idx}. {prize.name} (quantity: {prize.quantity})")


def configure_order(reader: InputReader, pm: PrizeManager) -> None:
    prizes = pm.get_prizes()
    if not prizes:
        print("No prizes configured.")
        return
    show_prizes(prizes)
    while True:
        raw = reader.read(
            "Enter new order as serial numbers (e.g. 2 1 3), or press Enter to keep: "
        )
        if not raw:
            return
        try:
            order = [int(x) for x in raw.replace(",", " ").split()]
        except ValueError:
            print("Please enter numbers only.")
            continue
        if pm.reorder_prizes(order):
            show_prizes(pm.get_prizes())
            return
        print("Invalid order: each serial number from 1 to N must appear exactly once.")


def describe_rules(prize: Prize) -> str:
    rules = ["previous winners are excluded"]
    if same_name(prize.associated_drawer, LI_BIN):
        rules.append("lottery person Li Bin: avoidance groups are NOT applied")
    else:
        if prize.avoid_groups:
            rules.append(
                "avoidance groups "
                + ", ".join(prize.avoid_groups)
                + " are drawn only after other members"
            )
        if prize.associated_drawer:
            rules.append(f"lottery person: {prize.associated_drawer}")
        if same_name(prize.associated_drawer, MA_JIAQI):
            rules.append("Cheng Ru Group protection applies if triggered")
    return "; ".join(rules)


def wait_while_paused(reader: InputReader) -> bool:
    """Block until 'continue' or 'terminate'. Returns True if the round was terminated."""
    print("[PAUSED] Type 'continue' to resume or 'terminate' to end this round.")
    while True:
        cmd = reader.read("> ").lower()
        if cmd == "continue":
            print("[RESUMED]")
            return False
        if cmd == "terminate":
            print("Round terminated by operator; remaining draws skipped.")
            return True
        print("Unknown command while paused.")


def run_round(
    reader: InputReader,
    lottery: LotteryManager,
    prize: Prize,
    index: int,
    total: int,
) -> None:
    print("-" * 60)
    print(f"Round {index}/{total}: {prize.name}")
    print(f"Quantity: {prize.quantity}")
    print(f"Rules: {describe_rules(prize)}")
    print("Commands during the draw: pause | continue | terminate")

    winners: list[User] = []
    terminated = False
    while len(winners) < prize.quantity and not terminated:
        cmd = reader.poll(ROUND_INTERVAL)
        if cmd is not None:
            if cmd == "pause":
                terminated = wait_while_paused(reader)
                continue
            if cmd == "terminate":
                print("Round terminated by operator; remaining draws skipped.")
                break
            # Any other input (blank line, stray 'continue') is ignored.
            continue

        position = len(winners) + 1
        print(f"Currently drawing the {ordinal(position)} winner...")
        user = lottery.draw_one(prize)
        if user is None:
            print("No eligible candidates remain for this prize.")
            break
        winners.append(user)
        print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

    lottery.finish_round(prize, winners)
    print(f"Round finished: {len(winners)} of {prize.quantity} winner(s) drawn for {prize.name}.")


def print_results(prizes: list[Prize], rm: ResultManager) -> None:
    print("\n" + "=" * 60)
    print("  FINAL WINNER LIST")
    print("=" * 60)
    ordered = sort_prizes_by_level(prizes)
    by_prize = rm.get_winners_by_prize(ordered)
    for prize in ordered:
        print(f"\n{prize.name}:")
        winners = by_prize.get(prize.name, [])
        if not winners:
            print("  (no winners)")
        for w in winners:
            print(f"  {w.order}. {w.user.name} ({w.user.department})")


def run(reader: InputReader) -> None:
    banner()
    lm = ListManager()
    users = choose_user_list(reader, lm)
    groups = show_groups(users, lm)

    pm = PrizeManager()
    print("\nPrize configuration:")
    configure_prizes(reader, pm, groups)
    configure_order(reader, pm)

    prizes = pm.get_prizes()
    if not prizes:
        print("No prizes configured. Exiting.")
        return

    lottery = LotteryManager(users)
    reader.read("\nPress Enter to start the lottery (or type 'exit' to quit): ")
    if normalize(_last_input(reader)) == "exit":
        return

    total = len(prizes)
    for idx, prize in enumerate(prizes, start=1):
        choice = reader.read(f"Round {idx}/{total} ({prize.name}): Enter to start, 'skip' to skip: ")
        if choice.lower() == "skip":
            print(f"Skipped {prize.name}.")
            continue
        run_round(reader, lottery, prize, idx, total)

    rm = lottery.result_manager
    print_results(prizes, rm)

    if reader.read("\nExport results to file? [y/n]: ").lower().startswith("y"):
        _, message = rm.export_to_csv(prizes)
        print(message)
    print("\nLottery finished. Thank you!")


def _last_input(reader: InputReader) -> str:
    """Helper retained for readability: returns the most recent line read by reader."""
    return getattr(reader, "_last", "")


def main() -> None:
    reader = InputReader()
    try:
        run(reader)
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
