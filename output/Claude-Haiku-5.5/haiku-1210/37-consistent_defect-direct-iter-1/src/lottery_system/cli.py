"""Command-line interaction for the team building lottery system."""

from .config import LOTTERY_PERSONS
from .models import Prize, User
from .services.list_manager import ListManager
from .services.lottery_manager import LotteryManager
from .services.prize_manager import PrizeManager
from .services.result_manager import ResultManager, level_rank


def ask(prompt: str) -> str:
    return input(prompt).strip()


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def show_groups(group_info: dict[str, int]) -> None:
    print("\nDepartment groups:")
    for department, count in group_info.items():
        print(f"  - {department}: {count} people")


# ---------------------------------------------------------------------- #
# Step 1: participant list
# ---------------------------------------------------------------------- #
def review_users(users: list[User], errors: list[str], list_manager: ListManager) -> list[User] | None:
    if errors:
        print("\nErrors found in list:")
        for error in errors:
            print("  - " + error)

    valid, duplicates = list_manager.validate_users(users)
    if duplicates:
        print("\nDuplicate names found (first occurrence kept):")
        for user in duplicates:
            print(f"  - {user.name} ({user.department})")

    if errors or duplicates:
        print("  [R] Remove invalid/duplicate data and continue")
        print("  [T] Terminate upload")
        if ask("Select: ").lower() != "r":
            print("Upload terminated.")
            return None

    if not valid:
        print("No valid participants available.")
        return None

    print(f"\nLoaded {len(valid)} participants.")
    show_groups(list_manager.get_group_info(valid))
    return valid


def load_users(list_manager: ListManager) -> list[User] | None:
    while True:
        print("\n=== Step 1: Load participant list ===")
        print("  1. Use built-in team building list")
        print("  2. Upload custom txt list (format: Name,Department Group)")
        print("  0. Exit")
        choice = ask("Select: ")
        if choice == "0":
            return None
        if choice == "1":
            users, errors = list_manager.load_default_list()
        elif choice == "2":
            path = ask("Path to txt file: ")
            users, errors = list_manager.load_custom_list(path)
        else:
            print("Invalid choice.")
            continue

        result = review_users(users, errors, list_manager)
        if result:
            return result
        print("Returning to list selection.")


# ---------------------------------------------------------------------- #
# Step 2: prize configuration
# ---------------------------------------------------------------------- #
def parse_group_selection(text: str, groups: list[str]) -> tuple[list[str], str | None]:
    selected: list[str] = []
    tokens = [token.strip() for token in text.split(",") if token.strip()]
    for token in tokens:
        group = None
        if token.isdigit():
            index = int(token)
            if 1 <= index <= len(groups):
                group = groups[index - 1]
        else:
            for candidate in groups:
                if candidate.casefold() == token.casefold():
                    group = candidate
                    break
        if group is None:
            return [], f"Unknown group: '{token}'"
        if group not in selected:
            selected.append(group)
    return selected, None


def prompt_avoid_groups(groups: list[str]) -> list[str]:
    print("Available groups:")
    for index, group in enumerate(groups, 1):
        print(f"  {index}. {group}")
    while True:
        text = ask("Avoid groups (numbers or names, comma separated; blank = none): ")
        if not text:
            return []
        selected, error = parse_group_selection(text, groups)
        if error:
            print(error)
            continue
        return selected


def prompt_drawer() -> str | None:
    print("Lottery persons:")
    for index, person in enumerate(LOTTERY_PERSONS, 1):
        print(f"  {index}. {person}")
    print("  0. None")
    while True:
        text = ask("Select lottery person (number, name, or blank for None): ")
        if not text or text == "0":
            return None
        if text.isdigit():
            index = int(text)
            if 1 <= index <= len(LOTTERY_PERSONS):
                return LOTTERY_PERSONS[index - 1]
            print("Invalid number.")
            continue
        return text


def show_prizes(prizes: list[Prize]) -> None:
    print("\nCurrent lottery rounds (in order):")
    if not prizes:
        print("  (no prizes configured)")
    for index, prize in enumerate(prizes, 1):
        drawer = prize.associated_drawer or "None"
        groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
        print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
              f"Lottery person: {drawer} | Avoid groups: {groups}")


def pick_prize(prizes: list[Prize]) -> int | None:
    if not prizes:
        print("No prizes configured.")
        return None
    text = ask("Prize serial number: ")
    if not text.isdigit() or not 1 <= int(text) <= len(prizes):
        print("Invalid serial number.")
        return None
    return int(text) - 1


def add_prize_flow(prize_manager: PrizeManager, groups: list[str]) -> None:
    name = ask("Prize name: ")
    if not name:
        print("Prize name cannot be empty.")
        return
    quantity_text = ask("Quantity: ")
    if not quantity_text.isdigit() or int(quantity_text) <= 0:
        print("Quantity must be a positive integer.")
        return
    drawer = prompt_drawer()
    avoid = prompt_avoid_groups(groups)
    try:
        prize_manager.add_prize(name, int(quantity_text), avoid, drawer)
        print(f"Prize added: {name}")
    except ValueError as exc:
        print(f"Error: {exc}")


def set_avoid_groups_flow(prize_manager: PrizeManager, groups: list[str]) -> None:
    prizes = prize_manager.get_prizes()
    index = pick_prize(prizes)
    if index is None:
        return
    prizes[index].avoid_groups = prompt_avoid_groups(groups)
    print("Avoid groups updated.")


def set_drawer_flow(prize_manager: PrizeManager) -> None:
    prizes = prize_manager.get_prizes()
    index = pick_prize(prizes)
    if index is None:
        return
    prizes[index].associated_drawer = prompt_drawer()
    print("Lottery person updated.")


def reorder_flow(prize_manager: PrizeManager) -> None:
    prizes = prize_manager.get_prizes()
    if len(prizes) < 2:
        print("At least two prizes are needed to reorder.")
        return
    text = ask("New order as serial numbers (e.g. '2 1 3'): ")
    tokens = text.replace(",", " ").split()
    if not tokens or not all(token.isdigit() for token in tokens):
        print("Please enter serial numbers only.")
        return
    if prize_manager.reorder_prizes([int(token) for token in tokens]):
        print("Round order updated.")
    else:
        print("Invalid order: every serial number must appear exactly once.")


def setup_prizes(prize_manager: PrizeManager, groups: list[str]) -> None:
    while True:
        print("\n=== Step 2: Prize configuration ===")
        show_prizes(prize_manager.get_prizes())
        print("  1. Load default prize library")
        print("  2. Add custom prize")
        print("  3. Set avoid groups for a prize")
        print("  4. Set lottery person for a prize")
        print("  5. Remove a prize")
        print("  6. Reorder lottery rounds")
        print("  7. Finish configuration and start lottery")
        choice = ask("Select: ")

        if choice == "1":
            errors = prize_manager.load_default_prizes()
            for error in errors:
                print(error)
            if not errors:
                print("Default prize library loaded.")
        elif choice == "2":
            add_prize_flow(prize_manager, groups)
        elif choice == "3":
            set_avoid_groups_flow(prize_manager, groups)
        elif choice == "4":
            set_drawer_flow(prize_manager)
        elif choice == "5":
            index = pick_prize(prize_manager.get_prizes())
            if index is not None and prize_manager.remove_prize(index + 1):
                print("Prize removed.")
        elif choice == "6":
            reorder_flow(prize_manager)
        elif choice == "7":
            if not prize_manager.get_prizes():
                print("Please configure at least one prize.")
                continue
            return
        else:
            print("Invalid choice.")


# ---------------------------------------------------------------------- #
# Step 3: lottery execution
# ---------------------------------------------------------------------- #
def await_action(draw_number: int) -> str:
    """Return 'draw' or 'terminate' according to operator commands."""
    while True:
        cmd = ask(f"[Enter] draw winner #{draw_number} | 'pause' | 'terminate': ").lower()
        if cmd in ("", "draw"):
            return "draw"
        if cmd == "terminate":
            return "terminate"
        if cmd == "pause":
            print("Lottery PAUSED. Type 'continue' to resume or 'terminate' to end this round.")
            while True:
                command = ask("paused> ").lower()
                if command == "continue":
                    print("Lottery resumed.")
                    return "draw"
                if command == "terminate":
                    return "terminate"
                print("Type 'continue' or 'terminate'.")
        print("Unknown command. Use Enter, 'pause' or 'terminate'.")


def run_rounds(prizes: list[Prize], lottery: LotteryManager, results: ResultManager) -> None:
    for round_no, prize in enumerate(prizes, 1):
        print(f"\n=== Round {round_no}: {prize.name} ===")
        print(f"Quantity: {prize.quantity} | Lottery person: "
              f"{prize.associated_drawer or 'None'}")
        print(f"Rule: {lottery.get_rule_description(prize)}")
        print(f"Eligible candidates: {len(lottery.get_eligible_pool(prize))}")

        round_winners = []
        for draw_no in range(1, prize.quantity + 1):
            if not lottery.get_eligible_pool(prize):
                print("No eligible candidates remain; this round ends early.")
                break

            if await_action(draw_no) == "terminate":
                print("Round terminated by operator; skipping remaining winners.")
                break

            print(f"Currently drawing the {ordinal(draw_no)} winner...")
            winner = lottery.draw(prize)
            if winner is None:
                print("No eligible candidates remain; this round ends early.")
                break

            results.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) "
                  f"for winning {prize.name}!")

        print(f"\nRound {round_no} results ({len(round_winners)} winner(s)):")
        if not round_winners:
            print("  (no winners)")
        for position, winner in enumerate(round_winners, 1):
            print(f"  {position}. {winner.name} ({winner.department})")


# ---------------------------------------------------------------------- #
# Step 4: summary and export
# ---------------------------------------------------------------------- #
def show_summary(results: ResultManager, prizes: list[Prize]) -> None:
    print("\n=== Final winner list (by prize level, then winning order) ===")
    winners = results.sorted_winners(prizes)
    if not winners:
        print("  (no winners)")
        return
    current = None
    for winner in winners:
        if winner.prize.name != current:
            current = winner.prize.name
            print(f"\n[{current}]")
        print(f"  - {winner.user.name} ({winner.user.department})")


def export_flow(results: ResultManager, prizes: list[Prize]) -> None:
    if ask("Export winner list to file? (y/n): ").lower() != "y":
        return
    _, message = results.export_to_csv(prizes)
    print(message)


# ---------------------------------------------------------------------- #
# Entry point
# ---------------------------------------------------------------------- #
def run() -> None:
    print("=" * 60)
    print("  Company Team Building - Smart Lottery System")
    print("=" * 60)

    list_manager = ListManager()
    users = load_users(list_manager)
    if users is None:
        print("Program exited.")
        return

    groups = list(list_manager.get_group_info(users).keys())

    prize_manager = PrizeManager()
    setup_prizes(prize_manager, groups)
    prizes = prize_manager.get_prizes()

    lottery = LotteryManager(users)
    results = ResultManager()

    print("\n=== Step 3: Lottery ===")
    print("Commands: Enter = draw next winner, 'pause' = pause, "
          "'continue' = resume, 'terminate' = end current round")
    run_rounds(prizes, lottery, results)

    show_summary(results, prizes)
    export_flow(results, prizes)
    print("\nLottery finished. Thank you!")


def main() -> None:
    try:
        run()
    except (EOFError, KeyboardInterrupt):
        print("\nProgram exited.")
