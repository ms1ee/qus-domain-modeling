"""Command-line interaction for the lottery system."""

import sys

from .models import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI, Prize
from .services.list_manager import ListManager
from .services.lottery_manager import LotteryManager
from .services.prize_manager import PrizeManager
from .services.result_manager import ResultManager, sort_prizes_by_level

DRAWERS = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]


def ask(prompt: str = "") -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit("Input closed. Exiting.")


def ask_yes_no(prompt: str) -> bool:
    return ask(f"{prompt} (y/n): ").lower() in ("y", "yes")


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


# ---------------------------------------------------------------- participants

def _review_list(list_mgr, users, errors):
    """Handle invalid lines and duplicates. Returns valid users or None if terminated."""
    if errors:
        print(f"{len(errors)} invalid line(s) detected:")
        for err in errors:
            print("  - " + err)
        choice = ask("[r] remove invalid data and continue / [q] terminate upload: ").lower()
        if choice != "r":
            return None
    valid, dups = list_mgr.validate_users(users)
    if dups:
        print(f"{len(dups)} duplicate name(s) detected:")
        for user in dups:
            print(f"  - {user.name} ({user.department})")
        choice = ask("[r] remove duplicates and continue / [q] terminate upload: ").lower()
        if choice != "r":
            return None
    if not valid:
        print("No valid participants found.")
        return None
    return valid


def setup_participants(list_mgr):
    while True:
        print("\n== Participant List ==")
        print("1. Load built-in default team building list")
        print("2. Upload custom txt list (format: Name,Department Group)")
        print("0. Exit")
        choice = ask("Select: ")
        if choice == "0":
            raise SystemExit("Goodbye.")
        if choice == "1":
            users, errors = list_mgr.load_default_list()
        elif choice == "2":
            path = ask("Enter txt file path (blank to go back): ")
            if not path:
                continue
            users, errors = list_mgr.load_custom_list(path)
            if not users and errors:
                for err in errors:
                    print("  - " + err)
                print("Upload terminated.")
                continue
        else:
            print("Invalid option.")
            continue
        result = _review_list(list_mgr, users, errors)
        if result:
            return result
        print("Upload terminated. Returning to participant menu.")


def show_groups(list_mgr, users):
    info = list_mgr.get_group_info(users)
    print(f"Total valid participants: {len(users)}")
    print("Department groups:")
    for dept, count in info.items():
        print(f"  {dept}: {count} people")


# ---------------------------------------------------------------- prizes

def show_prizes(prize_mgr):
    prizes = prize_mgr.get_prizes()
    if not prizes:
        print("No prizes configured.")
        return
    for i, prize in enumerate(prizes, 1):
        avoid = ", ".join(prize.avoid_groups) or "None"
        drawer = prize.associated_drawer or "None"
        print(f"{i}. {prize.name} | quantity: {prize.quantity} | "
              f"avoid groups: {avoid} | lottery person: {drawer}")


def _ask_groups(groups, current=None):
    print("Available department groups:")
    for i, group in enumerate(groups, 1):
        print(f"  {i}. {group}")
    raw = ask("Enter group numbers or names separated by commas (blank = none): ")
    selected: list[str] = []
    for token in (t.strip() for t in raw.split(",")):
        if not token:
            continue
        if token.isdigit() and 1 <= int(token) <= len(groups):
            name = groups[int(token) - 1]
        elif token in groups:
            name = token
        else:
            print(f"Unknown group ignored: {token}")
            continue
        if name not in selected:
            selected.append(name)
    return selected


def _ask_drawer():
    print("Lottery persons:")
    for i, drawer in enumerate(DRAWERS, 1):
        print(f"  {i}. {drawer}")
    raw = ask("Select number, type a custom name, or blank for none: ")
    if not raw:
        return None
    if raw.isdigit() and 1 <= int(raw) <= len(DRAWERS):
        return DRAWERS[int(raw) - 1]
    return raw


def _pick_prize(prize_mgr, prompt):
    prizes = prize_mgr.get_prizes()
    if not prizes:
        print("No prizes configured.")
        return None
    show_prizes(prize_mgr)
    raw = ask(prompt)
    if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
        print("Invalid prize number.")
        return None
    return prizes[int(raw) - 1]


def configure_prizes(prize_mgr, groups):
    while True:
        print("\n== Prize Configuration ==")
        print("1. Show prizes")
        print("2. Add custom prize")
        print("3. Set avoidance groups for a prize")
        print("4. Set associated lottery person for a prize")
        print("5. Reorder prize sequence")
        print("6. Load preset prize library")
        print("0. Done")
        choice = ask("Select: ")
        if choice == "1":
            show_prizes(prize_mgr)
        elif choice == "2":
            name = ask("Prize name: ")
            raw_qty = ask("Quantity: ")
            if not raw_qty.isdigit() or int(raw_qty) < 1:
                print("Quantity must be a positive integer.")
                continue
            avoid = _ask_groups(groups)
            drawer = _ask_drawer()
            try:
                prize_mgr.add_prize(name, int(raw_qty), avoid, drawer)
                print("Prize added.")
            except ValueError as exc:
                print(f"Error: {exc}")
        elif choice == "3":
            prize = _pick_prize(prize_mgr, "Prize number to configure: ")
            if prize:
                prize.avoid_groups = _ask_groups(groups, prize.avoid_groups)
                print("Avoidance groups updated.")
        elif choice == "4":
            prize = _pick_prize(prize_mgr, "Prize number to configure: ")
            if prize:
                prize.associated_drawer = _ask_drawer()
                print("Lottery person updated.")
        elif choice == "5":
            show_prizes(prize_mgr)
            raw = ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
            try:
                order = [int(x) for x in raw.split()]
            except ValueError:
                print("Invalid order input.")
                continue
            if prize_mgr.reorder_prizes(order):
                print("Prize sequence updated.")
            else:
                print("Invalid order: must contain every current serial number exactly once.")
        elif choice == "6":
            errors = prize_mgr.load_default_prizes()
            for err in errors:
                print("  - " + err)
            print("Preset prizes loaded.")
        elif choice == "0":
            if not prize_mgr.get_prizes():
                print("Please configure at least one prize.")
                continue
            return
        else:
            print("Invalid option.")


# ---------------------------------------------------------------- lottery

def describe_rule(prize: Prize) -> str:
    parts = []
    if prize.associated_drawer == LI_BIN:
        parts.append("Only previous winners are excluded (avoidance groups not applied)")
    else:
        parts.append("Previous winners are excluded")
        if prize.avoid_groups:
            parts.append("members of avoidance groups [" + ", ".join(prize.avoid_groups)
                         + "] are drawn after other members")
    if prize.associated_drawer == MA_JIAQI:
        parts.append("Cheng Ru Group protection applies if the last two results of "
                     "Chen Qixian/Jin Duo contain no Cheng Ru Group member")
    if prize.associated_drawer:
        parts.append(f"lottery person: {prize.associated_drawer}")
    return "; ".join(parts)


def _wait_resume() -> bool:
    """Wait while paused. Returns True to resume, False to terminate the round."""
    print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
    while True:
        cmd = ask("paused> ").lower()
        if cmd == "continue":
            return True
        if cmd == "terminate":
            return False
        print("Unknown command. Use 'continue' or 'terminate'.")


def _run_round(prize, lottery, result_mgr):
    drawn = 0
    while drawn < prize.quantity:
        cmd = ask("[Enter] draw next winner | 'pause' | 'terminate': ").lower()
        if cmd == "terminate":
            print("Round terminated and skipped.")
            return
        if cmd == "pause":
            if not _wait_resume():
                print("Round terminated and skipped.")
                return
        elif cmd not in ("", "continue"):
            print("Unknown command.")
            continue
        print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
        user = lottery.draw(prize)
        if user is None:
            print("No eligible participants remain for this prize.")
            return
        result_mgr.add_winner(user, prize)
        drawn += 1
        print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
    print(f"Round finished: {drawn} winner(s) drawn.")


def run_lottery(prize_mgr, users, result_mgr):
    lottery = LotteryManager(users)
    prizes = prize_mgr.get_prizes()
    total = len(prizes)
    for idx, prize in enumerate(prizes, 1):
        print(f"\n=== Round {idx}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {describe_rule(prize)}")
        _run_round(prize, lottery, result_mgr)


def show_summary(prizes, result_mgr):
    ordered = sort_prizes_by_level(prizes)
    by_prize = result_mgr.get_winners_by_prize(ordered)
    print("\n=== Final Winner List (by prize level, then winning order) ===")
    for prize in ordered:
        winners = by_prize[prize.name]
        print(f"\n[{prize.name}] ({len(winners)}/{prize.quantity})")
        if not winners:
            print("  (no winners)")
        for winner in winners:
            print(f"  #{winner.winning_order}: {winner.user.name} "
                  f"({winner.user.department}) - {winner.prize.name}")


# ---------------------------------------------------------------- main

def _main():
    print("=== Company Team Building Smart Lottery System ===")
    list_mgr = ListManager()
    prize_mgr = PrizeManager()
    result_mgr = ResultManager()

    users = setup_participants(list_mgr)
    print("\n== Valid Department Groups ==")
    show_groups(list_mgr, users)

    groups = list(list_mgr.get_group_info(users).keys())
    configure_prizes(prize_mgr, groups)

    if not ask_yes_no("Start the lottery now?"):
        print("Lottery cancelled.")
        return

    run_lottery(prize_mgr, users, result_mgr)

    prizes = prize_mgr.get_prizes()
    show_summary(prizes, result_mgr)

    if ask_yes_no("Export the winner list to a txt file?"):
        _, message = result_mgr.export_to_csv(prizes)
        print(message)
    print("Thank you for participating!")


def main():
    try:
        _main()
    except KeyboardInterrupt:
        print("\nInterrupted. Exiting.")
        sys.exit(130)
