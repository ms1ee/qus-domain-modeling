"""Command-line interaction for the lottery process."""

from __future__ import annotations

import re

from lottery_system.constants import LI_BIN, LOTTERY_PERSONS, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_rule
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


SEPARATOR = "=" * 64


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def ask(message: str = "") -> str:
    return input(message).strip()


# ----------------------------------------------------------------- list setup
def setup_users() -> list[User] | None:
    lm = ListManager()
    print("\n--- Participant List ---")
    print("1. Load built-in default team building list")
    print("2. Upload custom txt list (format: Name,Department per line)")
    print("0. Exit")

    while True:
        choice = ask("Select list source: ")
        if choice == "1":
            users, errors = lm.load_default_list()
            for err in errors:
                print("  " + err)
            break
        if choice == "2":
            path = ask("Enter txt file path: ").strip('"')
            users, errors = lm.load_custom_list(path)
            if errors:
                print("Invalid data found:")
                for err in errors:
                    print("  " + err)
                action = ask("Enter 'r' to remove invalid data and continue, "
                             "'t' to terminate upload: ").lower()
                if action != "r":
                    print("Upload terminated.")
                    return None
            break
        if choice == "0":
            return None
        print("Invalid option, please try again.")

    valid, duplicates = lm.validate_users(users)
    if duplicates:
        print("Duplicate names found (later occurrences):")
        for u in duplicates:
            print(f"  {u.name} ({u.department})")
        action = ask("Enter 'r' to remove duplicates and continue, 't' to terminate: ").lower()
        if action != "r":
            print("Upload terminated.")
            return None
        users = valid

    if not users:
        print("No valid participants found.")
        return None

    print(f"\nLoaded {len(users)} participants.")
    print_group_info(users, lm)
    return users


def print_group_info(users, lm: ListManager) -> None:
    print("Department groups:")
    for dept, count in lm.get_group_info(users).items():
        print(f"  - {dept}: {count} people")


# ------------------------------------------------------------- prize setup
def show_prizes(prizes) -> None:
    if not prizes:
        print("  (no prizes configured)")
        return
    for i, p in enumerate(prizes, start=1):
        avoid = ", ".join(p.avoid_groups) or "None"
        drawer = p.associated_drawer or "None"
        print(f"  {i}. {p.name} | Qty: {p.quantity} | Drawer: {drawer} | Avoid groups: {avoid}")


def parse_index(text: str, n: int) -> int | None:
    try:
        value = int(text)
    except ValueError:
        return None
    return value if 1 <= value <= n else None


def select_groups(groups: list[str]) -> list[str]:
    """Let the user pick multiple avoidance groups by number. Blank means none."""
    if not groups:
        return []
    print("Available groups:")
    for i, g in enumerate(groups, start=1):
        print(f"  {i}. {g}")
    while True:
        text = ask("Enter group numbers separated by commas (blank for none): ")
        if not text:
            return []
        parts = [p for p in re.split(r"[,\s]+", text) if p]
        indexes = [parse_index(p, len(groups)) for p in parts]
        if all(i is not None for i in indexes):
            chosen: list[str] = []
            for i in indexes:
                if groups[i - 1] not in chosen:
                    chosen.append(groups[i - 1])
            return chosen
        print("Invalid group number, please try again.")


def add_custom_prize(pm: PrizeManager, groups: list[str]) -> None:
    name = ask("Prize name: ")
    if not name:
        print("Prize name cannot be empty.")
        return
    while True:
        text = ask("Prize quantity: ")
        if text.isdigit() and int(text) > 0:
            quantity = int(text)
            break
        print("Quantity must be a positive integer.")
    print("Lottery persons: " + ", ".join(LOTTERY_PERSONS))
    drawer = ask("Associated lottery person (blank for none): ")
    avoid = select_groups(groups)
    try:
        pm.add_prize(name, quantity, avoid, drawer or None)
        print(f"Prize '{name}' added.")
    except ValueError as e:
        print(f"Error: {e}")


def configure_prize(pm: PrizeManager, groups: list[str]) -> None:
    prizes = pm.get_prizes()
    if not prizes:
        print("No prizes to configure.")
        return
    show_prizes(prizes)
    idx = parse_index(ask("Select prize serial number: "), len(prizes))
    if idx is None:
        print("Invalid serial number.")
        return
    prize = prizes[idx - 1]
    print(f"Configuring '{prize.name}'. Select new avoidance groups.")
    pm.set_avoid_groups(idx - 1, select_groups(groups))
    current = prize.associated_drawer or "None"
    drawer = ask(f"Associated lottery person [current: {current}] "
                 f"(blank keeps, '-' clears): ")
    if drawer == "-":
        pm.set_associated_drawer(idx - 1, None)
    elif drawer:
        pm.set_associated_drawer(idx - 1, drawer)
    print("Prize configuration updated.")


def reorder_prizes(pm: PrizeManager) -> None:
    prizes = pm.get_prizes()
    if not prizes:
        print("No prizes to reorder.")
        return
    show_prizes(prizes)
    text = ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
    try:
        order = [int(x) for x in re.split(r"[\s,]+", text) if x]
    except ValueError:
        print("Invalid input.")
        return
    if pm.reorder_prizes(order):
        print("Lottery sequence updated.")
        show_prizes(pm.get_prizes())
    else:
        print("Each serial number must be used exactly once.")


def setup_prizes(pm: PrizeManager, groups: list[str]) -> None:
    while True:
        print("\n--- Prize Configuration ---")
        show_prizes(pm.get_prizes())
        print("1. Load preset prizes")
        print("2. Add custom prize")
        print("3. Configure avoidance groups / associated lottery person")
        print("4. Reorder lottery sequence")
        print("5. Finish configuration")
        choice = ask("Select: ")
        if choice == "1":
            errors = pm.load_default_prizes()
            if errors:
                for err in errors:
                    print("  " + err)
            else:
                print("Preset prizes loaded.")
        elif choice == "2":
            add_custom_prize(pm, groups)
        elif choice == "3":
            configure_prize(pm, groups)
        elif choice == "4":
            reorder_prizes(pm)
        elif choice == "5":
            if pm.get_prizes():
                return
            print("Please add at least one prize.")
        else:
            print("Invalid option, please try again.")


# ----------------------------------------------------------- lottery process
def run_round(prize: Prize, lottery: LotteryManager) -> list[User]:
    """Run one prize round. Returns the users drawn in this round."""
    print(f"\n{SEPARATOR}")
    print(f"Prize: {prize.name} | Quantity: {prize.quantity}")
    print(f"Rule: {describe_rule(prize)}")
    print(SEPARATOR)
    print("Commands: Enter = draw next | 'pause' = pause | 'terminate' = end this round")

    round_winners: list[User] = []
    paused = False

    while len(round_winners) < prize.quantity:
        if paused:
            cmd = ask("[PAUSED] Type 'continue' to resume or 'terminate' to end round: ").lower()
            if cmd == "continue":
                paused = False
                print("Lottery resumed.")
            elif cmd == "terminate":
                print("Round terminated by operator.")
                break
            else:
                print("Lottery is paused. Use 'continue' or 'terminate'.")
            continue

        cmd = ask("> ").lower()
        if cmd == "pause":
            paused = True
            print("Lottery paused.")
            continue
        if cmd == "terminate":
            print("Round terminated by operator.")
            break
        if cmd not in ("", "draw"):
            print("Unknown command.")
            continue

        position = len(round_winners) + 1
        print(f"Currently drawing the {ordinal(position)} winner...")
        user = lottery.draw_one(prize)
        if user is None:
            print("No eligible candidates left for this prize. Round ends.")
            break
        round_winners.append(user)
        print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

    print(f"Round finished: {len(round_winners)}/{prize.quantity} winner(s) drawn.")
    if round_winners:
        print("Round results:")
        for i, u in enumerate(round_winners, start=1):
            print(f"  {i}. {u.name} ({u.department})")
    return round_winners


def print_summary(prizes: list[Prize], results: ResultManager) -> None:
    print(f"\n{SEPARATOR}")
    print("FINAL WINNER LIST (by prize level, then winning order)")
    print(SEPARATOR)
    grouped = results.get_winners_by_prize(prizes)
    for prize_name, winners in grouped.items():
        print(f"\n{prize_name}:")
        if not winners:
            print("  (no winners)")
        for w in winners:
            print(f"  {w.sequence}. {w.user.name} ({w.user.department})")


# -------------------------------------------------------------------- main
def run() -> None:
    print(SEPARATOR)
    print("Company Team Building Smart Lottery System")
    print(SEPARATOR)

    users = setup_users()
    if not users:
        print("Lottery setup terminated.")
        return

    lm = ListManager()
    groups = list(lm.get_group_info(users).keys())

    pm = PrizeManager()
    setup_prizes(pm, groups)
    prizes = pm.get_prizes()

    print("\nFinal lottery sequence:")
    show_prizes(prizes)
    if ask("Start lottery? (y/n): ").lower() != "y":
        print("Lottery cancelled.")
        return

    lottery = LotteryManager(users)
    results = ResultManager()

    for i, prize in enumerate(prizes, start=1):
        print(f"\n##### Round {i}/{len(prizes)} #####")
        for user in run_round(prize, lottery):
            results.add_winner(user, prize)

    print_summary(prizes, results)

    if ask("\nExport winner list to txt file? (y/n): ").lower() == "y":
        _, message = results.export_to_csv(prizes)
        print(message)

    print("\nLottery finished. Thank you!")


def main() -> None:
    try:
        run()
    except (KeyboardInterrupt, EOFError):
        print("\nLottery cancelled.")
