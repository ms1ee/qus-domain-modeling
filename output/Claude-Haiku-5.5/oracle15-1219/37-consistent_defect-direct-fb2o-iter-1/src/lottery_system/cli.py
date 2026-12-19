"""Command-line interaction for the lottery system."""

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ask(message: str) -> str:
    return input(message).strip()


def _ordinal(n: int) -> str:
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _parse_groups(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


class LotteryCLI:
    """Interactive command-line controller."""

    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building - Smart Lottery System")
        print("=" * 60)

        users = self._setup_list()
        if users is None:
            print("No participant list loaded. Exiting.")
            return

        groups = sorted({user.department for user in users})
        prize_manager = PrizeManager()
        self._configure_prizes(prize_manager, groups)
        prizes = prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured. Exiting.")
            return

        lottery = LotteryManager(users)
        results = ResultManager()
        self._run_lottery(prizes, lottery, results)
        self._show_summary(prizes, results)
        self._maybe_export(prizes, results)
        print("Thank you for using the Smart Lottery System.")

    # ----- List management -------------------------------------------------

    def _setup_list(self) -> list[User] | None:
        list_manager = ListManager()
        while True:
            print("\n--- Participant List ---")
            print("1) Use built-in team building list")
            print("2) Upload custom txt list")
            print("0) Exit")
            choice = _ask("Select an option: ")
            if choice == "1":
                users, errors = list_manager.load_default_list()
            elif choice == "2":
                path = _ask("Enter the path of the txt file: ")
                users, errors = list_manager.load_custom_list(path)
            elif choice == "0":
                return None
            else:
                print("Invalid option, please try again.")
                continue

            valid = self._verify_users(list_manager, users, errors)
            if valid is None:
                print("Upload terminated. Returning to the list menu.")
                continue

            info = list_manager.get_group_info(valid)
            print(f"\nLoaded {len(valid)} valid participant(s). Department groups:")
            for department in sorted(info):
                print(f"  - {department}: {info[department]} person(s)")
            return valid

    def _verify_users(
        self, list_manager: ListManager, users: list[User], errors: list[str]
    ) -> list[User] | None:
        valid, duplicates = list_manager.validate_users(users)
        if not errors and not duplicates:
            return valid

        print("\nData issues detected:")
        for error in errors:
            print(f"  [Format] {error}")
        for dup in duplicates:
            print(f"  [Duplicate] {dup.name} ({dup.department}) - duplicate name, skipped")
        print(f"Total: {len(errors)} format error(s), {len(duplicates)} duplicate(s).")

        while True:
            command = _ask(
                "Type 'remove' to discard invalid data and continue, "
                "or 'terminate' to abort this upload: "
            ).lower()
            if command == "remove":
                if not valid:
                    print("No valid participants remain.")
                    return None
                return valid
            if command == "terminate":
                return None
            print("Invalid command. Please type 'remove' or 'terminate'.")

    # ----- Prize configuration --------------------------------------------

    def _show_prizes(self, prizes) -> None:
        if not prizes:
            print("  (no prizes configured)")
            return
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Lottery person: {drawer}"
            )

    def _configure_prizes(self, prize_manager: PrizeManager, groups: list[str]) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1) Load preset prizes")
            print("2) Add custom prize")
            print("3) Set avoidance groups for a prize")
            print("4) Reorder lottery sequence")
            print("5) View prizes")
            print("6) Start lottery")
            choice = _ask("Select an option: ")

            if choice == "1":
                errors = prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  {error}")
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize(prize_manager, groups)
            elif choice == "3":
                self._set_avoid_groups(prize_manager, groups)
            elif choice == "4":
                self._reorder(prize_manager)
            elif choice == "5":
                print("\nCurrent prize sequence:")
                self._show_prizes(prize_manager.get_prizes())
            elif choice == "6":
                if not prize_manager.get_prizes():
                    print("Please configure at least one prize first.")
                    continue
                return
            else:
                print("Invalid option, please try again.")

    def _add_custom_prize(self, prize_manager: PrizeManager, groups: list[str]) -> None:
        name = _ask("Prize name: ")
        while True:
            raw = _ask("Quantity: ")
            if raw.isdigit() and int(raw) > 0:
                quantity = int(raw)
                break
            print("Please enter a positive integer.")
        print(f"Available groups: {', '.join(groups)}")
        avoid = _parse_groups(_ask("Avoidance groups (comma separated, blank for none): "))
        drawer = _ask("Associated lottery person (Chen Qixian / Jin Duo / Ma Jiaqi / Li Bin, blank for none): ")
        try:
            prize_manager.add_prize(name, quantity, avoid, drawer or None)
            print("Prize added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _set_avoid_groups(self, prize_manager: PrizeManager, groups: list[str]) -> None:
        prizes = prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes(prizes)
        raw = _ask("Enter the prize number: ")
        if not raw.isdigit():
            print("Invalid prize number.")
            return
        print(f"Available groups: {', '.join(groups)}")
        avoid = _parse_groups(_ask("Avoidance groups (comma separated, blank for none): "))
        if prize_manager.set_avoid_groups(int(raw) - 1, avoid):
            print("Avoidance groups updated.")
        else:
            print("Invalid prize number.")

    def _reorder(self, prize_manager: PrizeManager) -> None:
        prizes = prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes(prizes)
        raw = _ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(part) for part in raw.split()]
        except ValueError:
            print("Invalid input. Please enter numbers only.")
            return
        if prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._show_prizes(prize_manager.get_prizes())
        else:
            print("Invalid order. Each prize number must appear exactly once.")

    # ----- Lottery process -------------------------------------------------

    def _run_lottery(self, prizes, lottery: LotteryManager, results: ResultManager) -> None:
        print("\n" + "=" * 60)
        print("Lottery starts!")
        print("=" * 60)
        for round_no, prize in enumerate(prizes, start=1):
            print(f"\n=== Round {round_no}: {prize.name} | Quantity: {prize.quantity} ===")
            print(f"Rule: {lottery.get_rule_description(prize)}")
            round_winners = self._run_round(prize, lottery, results)
            print(f"\nResults for Round {round_no} ({prize.name}):")
            if not round_winners:
                print("  No winners in this round.")
            for position, user in enumerate(round_winners, start=1):
                print(f"  {position}. {user.name} ({user.department})")

    def _run_round(self, prize, lottery: LotteryManager, results: ResultManager) -> list[User]:
        winners: list[User] = []
        paused = False
        while len(winners) < prize.quantity:
            if paused:
                command = _ask("[PAUSED] Type 'continue' to resume or 'terminate' to end this round: ").lower()
                if command == "continue":
                    paused = False
                    print("Lottery resumed.")
                elif command == "terminate":
                    print("Round terminated.")
                    break
                else:
                    print("Lottery is paused.")
                continue

            position = len(winners) + 1
            command = _ask(
                f"Currently drawing the {_ordinal(position)} winner. "
                "Press Enter to draw, or type 'pause' / 'terminate': "
            ).lower()
            if command == "pause":
                paused = True
                print("Lottery paused.")
                continue
            if command == "terminate":
                print("Round terminated.")
                break
            if command == "continue":
                print("Lottery is already running.")
                continue
            if command not in ("", "draw"):
                print("Unknown command.")
                continue

            user = lottery.draw_next(prize)
            if user is None:
                print("No eligible candidates left for this prize. Round ends.")
                break
            results.add_winner(user, prize)
            winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        lottery.finish_round(prize, winners)
        return winners

    # ----- Results ---------------------------------------------------------

    def _show_summary(self, prizes, results: ResultManager) -> None:
        print("\n" + "=" * 60)
        print("Final Winner List (by prize level, high to low)")
        print("=" * 60)
        grouped = results.get_winners_by_prize(prizes)
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  No winners.")
            for position, winner in enumerate(winners, start=1):
                print(
                    f"  {position}. {winner.user.name} | {winner.user.department} | "
                    f"{winner.prize_name} | {winner.winning_time}"
                )

    def _maybe_export(self, prizes, results: ResultManager) -> None:
        answer = _ask("\nExport the winner list to file? (y/n): ").lower()
        if answer in ("y", "yes"):
            _, message = results.export_to_csv(prizes)
            print(message)


def main() -> None:
    """Program entry point."""
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
