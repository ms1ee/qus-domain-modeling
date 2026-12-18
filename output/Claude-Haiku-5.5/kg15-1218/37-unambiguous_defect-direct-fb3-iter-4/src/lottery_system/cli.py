"""Command-line interaction for the lottery process."""

from lottery_system.constants import LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ask(prompt: str = "") -> str:
    return input(prompt).strip()


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def show_group_info(list_mgr: ListManager, users: list[User]) -> list[str]:
    info = list_mgr.get_group_info(users)
    print("Department groups:")
    for i, (dept, count) in enumerate(info.items(), start=1):
        print(f"  {i}. {dept}: {count} people")
    return list(info.keys())


def report_list_issues(errors: list[str], duplicates: list[User]) -> None:
    if errors:
        print("\nInvalid data found:")
        for err in errors:
            print(f"  - {err}")
    if duplicates:
        print("\nDuplicate names found (later occurrences):")
        for user in duplicates:
            print(f"  - {user.name} ({user.department})")


def setup_user_list(list_mgr: ListManager) -> list[User] | None:
    """Step 1: load the participant list. Returns None if the user exits."""
    while True:
        print("\n=== Step 1: Participant List ===")
        print("1. Load built-in default team building list")
        print("2. Upload custom txt list (format per line: Name,Department)")
        print("0. Exit")
        choice = ask("Select an option: ")

        if choice == "0":
            return None
        if choice == "1":
            users, errors = list_mgr.load_default_list()
        elif choice == "2":
            path = ask("Enter the txt file path: ")
            users, errors = list_mgr.load_custom_list(path)
        else:
            print("Invalid option.")
            continue

        valid_users, duplicates = list_mgr.validate_users(users)
        if errors or duplicates:
            report_list_issues(errors, duplicates)
            print("Type 'remove' to discard invalid and duplicate entries and continue,")
            print("or 'terminate' to cancel this upload.")
            action = ask("Your choice: ").lower()
            if action != "remove":
                print("Upload cancelled.")
                continue

        if not valid_users:
            print("No valid participants available.")
            continue

        print(f"Loaded {len(valid_users)} participants.")
        show_group_info(list_mgr, valid_users)
        return valid_users


def choose_groups(groups: list[str]) -> list[str] | None:
    """Prompt for avoidance groups. Returns None on invalid input."""
    if not groups:
        return []
    print("Available groups:")
    for i, g in enumerate(groups, start=1):
        print(f"  {i}. {g}")
    text = ask("Select avoidance groups by number or name, comma-separated (blank = none): ")
    if not text:
        return []
    selected: list[str] = []
    for token in (t.strip() for t in text.split(",")):
        if not token:
            continue
        if token.isdigit() and 1 <= int(token) <= len(groups):
            group = groups[int(token) - 1]
        elif token in groups:
            group = token
        else:
            print(f"Unknown group: {token}")
            return None
        if group not in selected:
            selected.append(group)
    return selected


def print_prizes(prizes: list[Prize]) -> None:
    if not prizes:
        print("No prizes configured.")
        return
    for i, p in enumerate(prizes, start=1):
        drawer = p.associated_drawer or "None"
        avoid = ", ".join(p.avoid_groups) or "None"
        print(f"  {i}. {p.name} | quantity: {p.quantity} | drawer: {drawer} | avoid: {avoid}")


def add_custom_prize(prize_mgr: PrizeManager, groups: list[str]) -> None:
    name = ask("Prize name: ")
    qty_text = ask("Quantity: ")
    try:
        quantity = int(qty_text)
    except ValueError:
        print("Quantity must be an integer.")
        return
    drawer = ask("Associated lottery person (blank for none): ") or None
    avoid = choose_groups(groups)
    if avoid is None:
        return
    try:
        prize_mgr.add_prize(name, quantity, avoid, drawer)
        print("Prize added.")
    except ValueError as exc:
        print(f"Error: {exc}")


def setup_prizes(list_mgr: ListManager, users: list[User], prize_mgr: PrizeManager) -> bool:
    """Step 2: configure prizes. Returns False if the user exits."""
    groups = list(list_mgr.get_group_info(users).keys())
    while True:
        print("\n=== Step 2: Prize Configuration ===")
        print("1. Load default prize library")
        print("2. Add custom prize")
        print("3. Set avoidance groups for a prize")
        print("4. View prizes")
        print("5. Reorder lottery sequence")
        print("6. View department groups")
        print("7. Start lottery")
        print("0. Exit")
        choice = ask("Select an option: ")

        if choice == "0":
            return False
        elif choice == "1":
            errors = prize_mgr.load_default_prizes()
            if errors:
                for err in errors:
                    print(f"Error: {err}")
            else:
                print("Default prize library loaded.")
        elif choice == "2":
            add_custom_prize(prize_mgr, groups)
        elif choice == "3":
            prizes = prize_mgr.get_prizes()
            print_prizes(prizes)
            if not prizes:
                continue
            idx_text = ask("Enter prize serial number: ")
            if not idx_text.isdigit():
                print("Invalid serial number.")
                continue
            new_groups = choose_groups(groups)
            if new_groups is None:
                continue
            if prize_mgr.set_avoid_groups(int(idx_text), new_groups):
                print("Avoidance groups updated.")
            else:
                print("Invalid serial number.")
        elif choice == "4":
            print_prizes(prize_mgr.get_prizes())
        elif choice == "5":
            prizes = prize_mgr.get_prizes()
            print_prizes(prizes)
            if not prizes:
                continue
            text = ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
            try:
                order = [int(x) for x in text.replace(",", " ").split()]
            except ValueError:
                print("Invalid order input.")
                continue
            if prize_mgr.reorder_prizes(order):
                print("Lottery sequence updated.")
                print_prizes(prize_mgr.get_prizes())
            else:
                print("Invalid order: must be a permutation of all serial numbers.")
        elif choice == "6":
            show_group_info(list_mgr, users)
        elif choice == "7":
            if not prize_mgr.get_prizes():
                print("Please configure at least one prize first.")
                continue
            return True
        else:
            print("Invalid option.")


def describe_rules(prize: Prize) -> str:
    rules: list[str] = ["previous winners excluded"]
    if prize.associated_drawer == LI_BIN:
        rules.append("relaxed filtering: avoidance groups not applied")
    else:
        if prize.avoid_groups:
            rules.append("avoid groups: " + ", ".join(prize.avoid_groups))
        else:
            rules.append("no avoidance groups")
        if prize.associated_drawer == MA_JIAQI:
            rules.append("Cheng Ru group protection may apply")
    if prize.associated_drawer:
        rules.insert(0, f"lottery person: {prize.associated_drawer}")
    return "; ".join(rules)


def wait_while_paused() -> bool:
    """Block while paused. Returns True to resume, False to terminate the round."""
    print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
    while True:
        cmd = ask("> ").lower()
        if cmd == "continue":
            print("Lottery resumed.")
            return True
        if cmd == "terminate":
            return False
        print("Please type 'continue' or 'terminate'.")


def run_lottery(users: list[User], prizes: list[Prize], result_mgr: ResultManager) -> None:
    lottery = LotteryManager(users)
    for round_no, prize in enumerate(prizes, start=1):
        print(f"\n=== Round {round_no}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {describe_rules(prize)}")
        round_results: list[User] = []

        while len(round_results) < prize.quantity:
            cmd = ask("Press Enter to draw (or 'pause' / 'terminate'): ").lower()
            if cmd == "terminate":
                print("Round terminated; skipping to next round.")
                break
            if cmd == "pause":
                if not wait_while_paused():
                    print("Round terminated; skipping to next round.")
                    break
            elif cmd not in ("", "continue"):
                print("Unknown command.")
                continue

            position = len(round_results) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize; round ends.")
                break
            result_mgr.add_winner(winner, prize)
            round_results.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")

        print(f"\nRound {round_no} results ({prize.name}):")
        if not round_results:
            print("  No winners in this round.")
        for i, w in enumerate(round_results, start=1):
            print(f"  {i}. {w.name} ({w.department})")


def print_summary(prizes: list[Prize], result_mgr: ResultManager) -> None:
    print("\n=== Final Winner List ===")
    grouped = result_mgr.get_winners_by_prize(prizes)
    if not any(grouped.values()):
        print("No winners recorded.")
        return
    for prize_name, winners in grouped.items():
        if not winners:
            continue
        print(f"\n{prize_name}")
        for w in winners:
            print(f"  {w.order}. {w.user.name} ({w.user.department})")


def _run() -> None:
    print("=== Company Team Building Smart Lottery System ===")
    list_mgr = ListManager()
    users = setup_user_list(list_mgr)
    if users is None:
        print("Exited.")
        return

    prize_mgr = PrizeManager()
    if not setup_prizes(list_mgr, users, prize_mgr):
        print("Exited.")
        return

    prizes = prize_mgr.get_prizes()
    result_mgr = ResultManager()
    run_lottery(users, prizes, result_mgr)
    print_summary(prizes, result_mgr)

    answer = ask("\nExport the winner list to a txt file? (y/n): ").lower()
    if answer in ("y", "yes"):
        _, message = result_mgr.export_to_csv(prizes)
        print(message)
    print("Lottery finished. Thank you!")


def main() -> None:
    try:
        _run()
    except (KeyboardInterrupt, EOFError):
        print("\nProgram exited.")


if __name__ == "__main__":
    main()
