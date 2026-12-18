"""Command-line interface for the team building smart lottery system."""

import sys

from lottery_system.models import LI_BIN, Prize, User, normalize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ask(prompt: str) -> str:
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def ask_int(prompt: str, minimum: int = 1) -> int:
    while True:
        raw = ask(prompt)
        try:
            value = int(raw)
        except ValueError:
            print("Please enter a valid integer.")
            continue
        if value < minimum:
            print(f"Please enter a number >= {minimum}.")
            continue
        return value


def print_header(title: str) -> None:
    print()
    print("=" * 60)
    print(title)
    print("=" * 60)


def ordinal(number: int) -> str:
    if 11 <= number % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


# ----- user list selection ----------------------------------------------

def select_user_list(list_mgr: ListManager) -> list[User] | None:
    while True:
        print_header("Step 1: Load Participant List")
        print("1. Use built-in team building list")
        print("2. Upload custom txt list")
        print("0. Exit")
        choice = ask("Select an option: ")

        if choice == "1":
            users, _ = list_mgr.load_default_list()
            print(f"Default list loaded: {len(users)} participants.")
            return users

        if choice == "2":
            users = load_custom_users(list_mgr)
            if users is not None:
                return users
            continue

        if choice == "0":
            return None

        print("Invalid option.")


def load_custom_users(list_mgr: ListManager) -> list[User] | None:
    path = ask("Enter the txt file path (or 'q' to go back): ")
    if path.lower() == "q" or not path:
        return None

    users, errors = list_mgr.load_custom_list(path)
    if errors:
        print("\nFile problems detected:")
        for error in errors:
            print(f"  - {error}")
        if not users:
            print("No valid data could be loaded.")

    valid, duplicates = list_mgr.validate_users(users)
    if duplicates:
        print("\nDuplicate names detected (later occurrences):")
        for user in duplicates:
            print(f"  - {user.name} ({user.department})")

    if errors or duplicates:
        choice = ask(
            "Enter 'r' to remove invalid/duplicate entries and continue, "
            "or 'q' to terminate the upload: "
        ).lower()
        if choice != "r":
            print("Upload terminated.")
            return None

    if not valid:
        print("No valid participants remain. Upload cancelled.")
        return None

    print(f"Custom list loaded: {len(valid)} valid participants.")
    show_groups(list_mgr, valid)
    return valid


def show_groups(list_mgr: ListManager, users: list[User]) -> None:
    info = list_mgr.get_group_info(users)
    print("\nCurrent department groups:")
    for department, count in info.items():
        print(f"  {department}: {count} people")


# ----- prize configuration ----------------------------------------------

def add_custom_prize(prize_mgr: PrizeManager, users: list[User]) -> None:
    name = ask("Prize name: ")
    quantity = ask_int("Prize quantity: ")
    raw_groups = ask("Avoidance groups (comma-separated, blank for none): ")
    groups = [group.strip() for group in raw_groups.split(",") if group.strip()]
    drawer = ask("Associated lottery person (blank for none): ")

    known = {normalize(user.department) for user in users}
    for group in groups:
        if normalize(group) not in known:
            print(f"Warning: group '{group}' does not match any department in the list.")

    try:
        prize_mgr.add_prize(name, quantity, groups, drawer or None)
    except ValueError as exc:
        print(f"Error: {exc}")
        return
    print("Prize added.")


def show_prizes(prize_mgr: PrizeManager) -> None:
    prizes = prize_mgr.get_prizes()
    if not prizes:
        print("No prizes configured.")
        return
    print("\nCurrent prize sequence:")
    for index, prize in enumerate(prizes, start=1):
        groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
        drawer = prize.associated_drawer or "None"
        print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
              f"Avoid groups: {groups} | Lottery person: {drawer}")


def reorder_prizes(prize_mgr: PrizeManager) -> None:
    show_prizes(prize_mgr)
    if not prize_mgr.get_prizes():
        return
    raw = ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
    try:
        order = [int(token) for token in raw.split()]
    except ValueError:
        print("Invalid input: please enter integers only.")
        return
    if prize_mgr.reorder_prizes(order):
        print("Prize sequence updated.")
        show_prizes(prize_mgr)
    else:
        print("Invalid order: every serial number must appear exactly once.")


def configure_prizes(prize_mgr: PrizeManager, list_mgr: ListManager, users: list[User]) -> list[Prize] | None:
    while True:
        print_header("Step 2: Prize Configuration")
        print("1. Load preset prize library")
        print("2. Add custom prize")
        print("3. View prizes")
        print("4. Reorder prizes")
        print("5. View department groups")
        print("6. Confirm and start lottery")
        print("0. Exit")
        choice = ask("Select an option: ")

        if choice == "1":
            errors = prize_mgr.load_default_prizes()
            for error in errors:
                print(f"  - {error}")
            print("Preset prizes loaded.")
        elif choice == "2":
            add_custom_prize(prize_mgr, users)
        elif choice == "3":
            show_prizes(prize_mgr)
        elif choice == "4":
            reorder_prizes(prize_mgr)
        elif choice == "5":
            show_groups(list_mgr, users)
        elif choice == "6":
            prizes = prize_mgr.get_prizes()
            if not prizes:
                print("Please add at least one prize first.")
                continue
            return prizes
        elif choice == "0":
            return None
        else:
            print("Invalid option.")


# ----- lottery process ---------------------------------------------------

def describe_rules(prize: Prize, lottery: LotteryManager) -> list[str]:
    rules: list[str] = []
    drawer = prize.associated_drawer
    if drawer:
        rules.append(f"Lottery person: {drawer}")
    rules.append("Previous winners are excluded.")
    if drawer and normalize(drawer) == normalize(LI_BIN):
        rules.append("Special rule: avoidance groups are not applied.")
    elif prize.avoid_groups:
        rules.append(
            f"Avoidance groups ({', '.join(prize.avoid_groups)}): "
            "members are drawn only after other members."
        )
    if lottery.is_fallback_active(prize):
        rules.append("Cheng Ru Group protection active: pool limited to Cheng Ru Group members.")
    return rules


def handle_pause() -> bool:
    """Returns True if the current round should be terminated."""
    print("Lottery paused.")
    while True:
        command = ask("Type 'continue' to resume or 'terminate' to end this round: ").lower()
        if command == "continue":
            print("Lottery resumed.")
            return False
        if command == "terminate":
            print("Current round terminated.")
            return True
        print("Unknown command.")


def run_lottery(prizes: list[Prize], lottery: LotteryManager) -> None:
    total = len(prizes)
    for index, prize in enumerate(prizes, start=1):
        print_header(f"Round {index}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        for rule in describe_rules(prize, lottery):
            print(f"  Rule: {rule}")

        round_winners: list[User] = []
        while len(round_winners) < prize.quantity:
            command = ask("Press Enter to draw the next winner (or 'pause' / 'terminate'): ").lower()
            if command == "pause":
                if handle_pause():
                    break
                continue
            if command == "terminate":
                print("Current round terminated; skipping remaining draws.")
                break
            if command:
                print("Unknown command. Use Enter, 'pause' or 'terminate'.")
                continue

            position = len(round_winners) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            winner = lottery.draw(prize)
            if winner is None:
                print("No eligible candidates remain for this prize.")
                break
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")

        print(f"\nRound {index} results ({prize.name}):")
        if round_winners:
            for position, winner in enumerate(round_winners, start=1):
                print(f"  {position}. {winner.name} ({winner.department})")
        else:
            print("  No winners in this round.")


def show_summary(prizes: list[Prize], result_manager: ResultManager) -> None:
    print_header("Final Winner List")
    grouped = result_manager.get_winners_by_prize(prizes)
    for prize_name, winners in grouped.items():
        print(f"\n{prize_name}")
        if not winners:
            print("  (no winners)")
            continue
        for position, winner in enumerate(winners, start=1):
            print(f"  {position}. {winner.user.name} ({winner.user.department})")


def offer_export(prizes: list[Prize], result_manager: ResultManager) -> None:
    choice = ask("\nExport winner list to a txt file (CSV format)? (y/n): ").lower()
    if choice in ("y", "yes"):
        _, message = result_manager.export_to_csv(prizes)
        print(message)


# ----- entry point -------------------------------------------------------

def run() -> None:
    print_header("Company Team Building Smart Lottery System")
    list_mgr = ListManager()

    users = select_user_list(list_mgr)
    if users is None:
        print("Program exited.")
        return

    prize_mgr = PrizeManager()
    prizes = configure_prizes(prize_mgr, list_mgr, users)
    if prizes is None:
        print("Program exited.")
        return

    lottery = LotteryManager(users)
    print_header("Step 3: Lottery Process")
    print("Commands: Enter = draw next, 'pause' = interrupt, 'terminate' = end current round.")
    run_lottery(prizes, lottery)

    show_summary(prizes, lottery.result_manager)
    offer_export(prizes, lottery.result_manager)
    print("\nLottery finished. Thank you!")


def main() -> int:
    try:
        run()
    except (KeyboardInterrupt, EOFError):
        print("\nProgram interrupted. Exiting.")
        return 1
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
