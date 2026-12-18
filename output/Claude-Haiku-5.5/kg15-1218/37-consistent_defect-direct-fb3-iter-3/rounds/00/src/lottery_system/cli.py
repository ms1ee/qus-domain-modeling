"""Command-line interaction for the lottery system."""

from __future__ import annotations

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ask(prompt: str) -> str:
    return input(prompt).strip()


def _title(text: str) -> None:
    print("\n" + "=" * 64)
    print(text)
    print("=" * 64)


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


# ----- participant list -------------------------------------------------
def _verify_users(list_mgr: ListManager, users: list[User],
                  errors: list[str]) -> list[User] | None:
    valid, duplicates = list_mgr.validate_users(users)
    if not errors and not duplicates:
        print(f"Loaded {len(valid)} valid participant(s).")
        return valid

    print("Problems detected in the list:")
    for error in errors:
        print(f"  - {error}")
    for dup in duplicates:
        print(f"  - Duplicate: {dup.name} ({dup.department}) appears more than once "
              "and will be ignored.")
    print(f"Valid entries: {len(valid)}")

    while True:
        cmd = _ask("Type 'r' to remove invalid data and continue, "
                   "or 'q' to terminate upload: ").lower()
        if cmd == "r":
            if not valid:
                print("No valid entries remain. Upload terminated.")
                return None
            return valid
        if cmd == "q":
            print("Upload terminated.")
            return None
        print("Unknown command.")


def _show_groups(users: list[User]) -> None:
    counts = ListManager().get_group_info(users)
    _title("Department groups")
    for group, count in counts.items():
        print(f"  {group}: {count} person(s)")
    print(f"  Total: {len(users)} person(s) in {len(counts)} group(s)")


def _setup_users() -> list[User] | None:
    list_mgr = ListManager()
    while True:
        _title("Participant list")
        print("  1. Load built-in default team building list")
        print("  2. Upload custom txt list (format: Name,Department Group per line)")
        print("  0. Exit")
        choice = _ask("Select: ")
        if choice == "0":
            return None
        if choice == "1":
            users, errors = list_mgr.load_default_list()
        elif choice == "2":
            path = _ask("Enter txt file path: ")
            users, errors = list_mgr.load_custom_list(path)
        else:
            print("Invalid option.")
            continue
        valid = _verify_users(list_mgr, users, errors)
        if valid is None:
            continue
        return valid


# ----- prize configuration ----------------------------------------------
def _parse_groups(text: str) -> list[str]:
    return [g.strip() for g in text.split(",") if g.strip()]


def _show_prizes(prize_mgr: PrizeManager) -> None:
    prizes = prize_mgr.get_prizes()
    _title("Prize list (lottery order)")
    if not prizes:
        print("  (no prizes configured)")
    for idx, prize in enumerate(prizes, 1):
        groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        drawer = prize.associated_drawer or "none"
        print(f"  {idx}. {prize.name} | quantity: {prize.quantity} | "
              f"avoid groups: {groups} | lottery person: {drawer}")


def _add_custom_prize(prize_mgr: PrizeManager) -> None:
    name = _ask("Prize name: ")
    while True:
        qty_text = _ask("Quantity: ")
        if qty_text.isdigit() and int(qty_text) > 0:
            quantity = int(qty_text)
            break
        print("Quantity must be a positive integer.")
    groups = _parse_groups(_ask("Avoidance groups (comma separated, optional): "))
    drawer = _ask("Associated lottery person (optional): ")
    try:
        prize_mgr.add_prize(name, quantity, groups, drawer or None)
        print("Prize added.")
    except ValueError as exc:
        print(f"Cannot add prize: {exc}")


def _set_avoid_groups(prize_mgr: PrizeManager) -> None:
    _show_prizes(prize_mgr)
    prizes = prize_mgr.get_prizes()
    if not prizes:
        return
    text = _ask("Select prize number: ")
    if not text.isdigit() or not 1 <= int(text) <= len(prizes):
        print("Invalid prize number.")
        return
    prize = prizes[int(text) - 1]
    groups = _parse_groups(_ask("Avoidance groups (comma separated, empty to clear): "))
    prize_mgr.set_avoid_groups(prize.name, groups)
    print("Avoidance groups updated.")


def _reorder(prize_mgr: PrizeManager) -> None:
    _show_prizes(prize_mgr)
    raw = _ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
    try:
        order = [int(x) for x in raw.split()]
    except ValueError:
        print("Serial numbers must be integers.")
        return
    if prize_mgr.reorder_prizes(order):
        print("Prize order updated.")
        _show_prizes(prize_mgr)
    else:
        print("Invalid order: must include every current serial number exactly once.")


def _configure_prizes(prize_mgr: PrizeManager) -> bool:
    """Returns True to start the lottery, False to quit."""
    while True:
        _title("Prize configuration")
        print("  1. Load preset prizes")
        print("  2. Add custom prize")
        print("  3. Set avoidance groups for a prize")
        print("  4. Reorder prizes")
        print("  5. View prizes")
        print("  6. Start lottery")
        print("  0. Exit")
        choice = _ask("Select: ")
        if choice == "1":
            errors = prize_mgr.load_default_prizes()
            if errors:
                for error in errors:
                    print(f"  - {error}")
            else:
                print("Preset prizes loaded.")
        elif choice == "2":
            _add_custom_prize(prize_mgr)
        elif choice == "3":
            _set_avoid_groups(prize_mgr)
        elif choice == "4":
            _reorder(prize_mgr)
        elif choice == "5":
            _show_prizes(prize_mgr)
        elif choice == "6":
            if not prize_mgr.get_prizes():
                print("No prizes configured. Add or load prizes first.")
                continue
            return True
        elif choice == "0":
            return False
        else:
            print("Invalid option.")


# ----- lottery process --------------------------------------------------
def _run_round(idx: int, total: int, prize: Prize, lottery: LotteryManager,
               results: ResultManager) -> None:
    _title(f"Round {idx}/{total}: {prize.name} | Quantity: {prize.quantity}")
    print(f"Rules: {lottery.describe_rules(prize)}")
    print("Commands: Enter = draw next winner, 'pause', 'terminate'; "
          "'continue' resumes after a pause.")

    round_winners: list[User] = []
    drawn = 0
    paused = False
    while drawn < prize.quantity:
        if paused:
            cmd = _ask("[PAUSED] Type 'continue' to resume or 'terminate' to end this round: ").lower()
            if cmd == "continue":
                paused = False
                print("Lottery resumed.")
            elif cmd == "terminate":
                print("Round terminated.")
                break
            else:
                print("Unknown command.")
            continue

        cmd = _ask(f"Press Enter to draw winner #{drawn + 1} (or 'pause' / 'terminate'): ").lower()
        if cmd == "pause":
            paused = True
            print("Lottery paused.")
            continue
        if cmd == "terminate":
            print("Round terminated.")
            break
        if cmd != "":
            print("Unknown command.")
            continue

        print(f"Currently drawing the {_ordinal(drawn + 1)} winner...")
        user = lottery.draw_next(prize)
        if user is None:
            print("No eligible candidates remain for this prize. Round ends.")
            break
        drawn += 1
        round_winners.append(user)
        results.add_winner(user, prize)
        print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

    lottery.finish_round(prize, round_winners)

    print(f"\nRound {idx} results ({prize.name}):")
    if not round_winners:
        print("  (no winners)")
    for order, user in enumerate(round_winners, 1):
        print(f"  {order}. {user.name} ({user.department})")


def _show_summary(results: ResultManager, prizes: list[Prize]) -> None:
    grouped = results.get_winners_by_prize(prizes)
    _title("Final winner list (by prize level, then winning order)")
    for prize_name, winners in grouped.items():
        print(f"\n{prize_name}:")
        if not winners:
            print("  (no winners)")
        for order, winner in enumerate(winners, 1):
            print(f"  {order}. {winner.user.name} | {winner.user.department} | "
                  f"{prize_name} | {winner.timestamp}")


def _run_lottery(prize_mgr: PrizeManager, users: list[User]) -> None:
    prizes = prize_mgr.get_prizes()
    lottery = LotteryManager(users)
    results = ResultManager()

    for idx, prize in enumerate(prizes, 1):
        _run_round(idx, len(prizes), prize, lottery, results)

    _show_summary(results, prizes)

    if _ask("Export winner list to txt/CSV file? (y/n): ").lower() in ("y", "yes"):
        _, message = results.export_to_csv(prizes)
        print(message)


# ----- entry point ------------------------------------------------------
def _run() -> None:
    _title("Company Team Building Smart Lottery System")
    users = _setup_users()
    if users is None:
        print("Goodbye.")
        return

    _show_groups(users)

    prize_mgr = PrizeManager()
    if not _configure_prizes(prize_mgr):
        print("Goodbye.")
        return

    _run_lottery(prize_mgr, users)
    print("\nLottery finished. Goodbye.")


def main() -> None:
    try:
        _run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
