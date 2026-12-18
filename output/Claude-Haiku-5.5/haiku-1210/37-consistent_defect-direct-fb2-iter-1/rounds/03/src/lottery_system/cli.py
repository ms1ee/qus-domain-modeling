"""Command-line interaction: list setup, prize configuration, lottery control and results."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner


def ask(prompt: str) -> str:
    """Read a stripped line from the user."""
    return input(prompt).strip()


def ordinal(n: int) -> str:
    """Return the English ordinal form of n (1 -> 1st)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def print_header(title: str) -> None:
    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


# ---------------------------------------------------------------- list setup

def show_groups(users: list[User], list_manager: ListManager) -> None:
    info = list_manager.get_group_info(users)
    print("Department groups:")
    for department, count in sorted(info.items()):
        print(f"  - {department}: {count} people")


def load_users(list_manager: ListManager) -> list[User] | None:
    """Interactive list loading and verification. Returns None if terminated."""
    while True:
        print_header("Step 1: Load participant list")
        print("1. Load built-in default team building list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        choice = ask("Select option: ")

        if choice == "1":
            users, errors = list_manager.load_default_list()
        elif choice == "2":
            path = ask("Path to txt file: ")
            users, errors = list_manager.load_custom_list(path)
        else:
            print("Invalid option, please try again.")
            continue

        if errors:
            print("Problems found in the list:")
            for error in errors:
                print(f"  - {error}")
            action = ask(
                "Enter 'c' to continue with valid records only, "
                "'r' to re-upload, 't' to terminate: "
            ).lower()
            if action == "r":
                continue
            if action != "c":
                return None

        valid, duplicates = list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (later occurrences):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")
            action = ask(
                "Enter 'k' to keep the first occurrence and remove duplicates, "
                "'t' to terminate: "
            ).lower()
            if action != "k":
                return None

        if not valid:
            print("No valid participants remain. Please load the list again.")
            continue

        print(f"Loaded {len(valid)} valid participants.")
        show_groups(valid, list_manager)
        return valid


# ------------------------------------------------------------ prize config

def show_prizes(prize_manager: PrizeManager) -> None:
    prizes = prize_manager.get_prizes()
    if not prizes:
        print("No prizes configured.")
        return
    print("Current lottery sequence:")
    for index, prize in enumerate(prizes, start=1):
        groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        drawer = prize.associated_drawer or "none"
        print(
            f"  {index}. {prize.name} | quantity: {prize.quantity} | "
            f"avoid groups: {groups} | lottery person: {drawer}"
        )


def add_custom_prize(prize_manager: PrizeManager, groups: list[str]) -> None:
    name = ask("Prize name: ")
    quantity_text = ask("Quantity: ")
    try:
        quantity = int(quantity_text)
    except ValueError:
        print("Quantity must be an integer.")
        return

    avoid_text = ask("Avoidance groups (comma-separated, empty for none): ")
    avoid_groups = [g.strip() for g in avoid_text.split(",") if g.strip()]
    for group in avoid_groups:
        if group not in groups:
            print(f"  Warning: group '{group}' is not in the participant list.")

    drawer = ask("Associated lottery person (empty for none): ") or None
    try:
        prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        print(f"Prize '{name.strip()}' added.")
    except ValueError as exc:
        print(f"Cannot add prize: {exc}")


def reorder_prizes(prize_manager: PrizeManager) -> None:
    show_prizes(prize_manager)
    if not prize_manager.get_prizes():
        return
    text = ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
    try:
        order = [int(token) for token in text.split()]
    except ValueError:
        print("Invalid input: serial numbers must be integers.")
        return
    if prize_manager.reorder_prizes(order):
        print("Lottery sequence updated.")
        show_prizes(prize_manager)
    else:
        print("Invalid order: each serial number must appear exactly once.")


def configure_prizes(prize_manager: PrizeManager, users: list[User],
                     list_manager: ListManager) -> None:
    """Interactive prize configuration. Returns when the lottery should start."""
    groups = list(list_manager.get_group_info(users).keys())
    while True:
        print_header("Step 2: Prize configuration")
        print("1. Load default prize library")
        print("2. Add custom prize")
        print("3. Show prizes")
        print("4. Reorder lottery sequence")
        print("5. Show department groups")
        print("6. Start lottery")
        choice = ask("Select option: ")

        if choice == "1":
            errors = prize_manager.load_default_prizes()
            if errors:
                for error in errors:
                    print(f"  - {error}")
            else:
                print("Default prizes loaded.")
            show_prizes(prize_manager)
        elif choice == "2":
            add_custom_prize(prize_manager, groups)
        elif choice == "3":
            show_prizes(prize_manager)
        elif choice == "4":
            reorder_prizes(prize_manager)
        elif choice == "5":
            show_groups(users, list_manager)
        elif choice == "6":
            if not prize_manager.get_prizes():
                print("Please configure at least one prize before starting.")
                continue
            return
        else:
            print("Invalid option, please try again.")


# ---------------------------------------------------------------- lottery

def run_round(prize: Prize, lottery: LotteryManager,
              results: ResultManager) -> list[User]:
    """Run one prize round with pause / continue / terminate control."""
    drawn: list[User] = []
    paused = False

    while len(drawn) < prize.quantity:
        if paused:
            command = ask("Paused. Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if command == "continue":
                paused = False
                print("Lottery resumed.")
            elif command == "terminate":
                print("Round terminated by operator.")
                break
            else:
                print("Unknown command.")
            continue

        command = ask(
            f"[Enter] draw the {ordinal(len(drawn) + 1)} winner | "
            "'pause' | 'terminate': "
        ).lower()
        if command == "pause":
            paused = True
            print("Lottery paused.")
            continue
        if command == "terminate":
            print("Round terminated by operator.")
            break
        if command == "continue":
            print("Lottery is not paused.")
            continue
        if command != "":
            print("Unknown command.")
            continue

        print(f"Currently drawing the {ordinal(len(drawn) + 1)} winner...")
        user = lottery.draw_winner(prize)
        if user is None:
            print("No eligible participants remain for this prize. Round ends.")
            break
        results.add_winner(user, prize)
        drawn.append(user)
        print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

    return drawn


def run_lottery(prizes: list[Prize], users: list[User]) -> ResultManager:
    """Run all prize rounds in sequence and return the recorded results."""
    lottery = LotteryManager(users)
    results = ResultManager()

    for index, prize in enumerate(prizes, start=1):
        print_header(f"Round {index}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rules(prize)}")
        print(f"Eligible participants now: {len(lottery.get_eligible_pool(prize))}")

        drawn = run_round(prize, lottery, results)

        print(f"\nRound {index} results (winning order):")
        if not drawn:
            print("  (no winners)")
        for position, user in enumerate(drawn, start=1):
            print(f"  {position}. {user.name} ({user.department})")

    return results


def show_summary(prizes: list[Prize], results: ResultManager) -> None:
    print_header("Final winner list (by prize level, high to low)")
    grouped = results.get_winners_by_prize(prizes)
    for prize_name, winners in grouped.items():
        print(prize_name)
        if not winners:
            print("  (no winners)")
        for position, winner in enumerate(winners, start=1):
            _print_winner(position, winner)


def _print_winner(position: int, winner: Winner) -> None:
    print(
        f"  {position}. {winner.user.name} ({winner.user.department}) "
        f"- {winner.winning_time}"
    )


# ------------------------------------------------------------------- main

def main() -> int:
    try:
        print_header("Company Team Building Smart Lottery System")
        list_manager = ListManager()

        users = load_users(list_manager)
        if users is None:
            print("Upload terminated. Exiting.")
            return 0

        prize_manager = PrizeManager()
        configure_prizes(prize_manager, users, list_manager)
        prizes = prize_manager.get_prizes()

        results = run_lottery(prizes, users)
        show_summary(prizes, results)

        if ask("Export winner list to file? (y/n): ").lower() == "y":
            _, message = results.export_to_csv(prizes)
            print(message)

        print("Lottery finished. Thank you!")
        return 0
    except (KeyboardInterrupt, EOFError):
        print("\nInput closed. Exiting.")
        return 1
