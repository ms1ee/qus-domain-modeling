"""Command-line interface for the team building lottery system."""

from __future__ import annotations

from lottery_system.models import LI_BIN, MA_JIAQI, Prize, User, normalize_text
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

BANNER = "=" * 56 + "\n   Company Team Building Smart Lottery System\n" + "=" * 56
MENU = """
---------------- Main Menu ----------------
1. Load participant list
2. View department groups
3. Configure prizes
4. Start lottery
5. View winner results
6. Export results (CSV in .txt)
0. Exit
-------------------------------------------"""

PRIZE_MENU = """
---------------- Prize Configuration ----------------
1. Load default prize library
2. Add custom prize
3. Set avoidance groups for a prize
4. Set associated lottery person for a prize
5. Reorder prize sequence
6. Show prizes
0. Back
-----------------------------------------------------"""


def ordinal(number: int) -> str:
    """Return the English ordinal form of a positive integer."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def describe_rule(prize: Prize) -> str:
    """Build a human-readable rule description for a prize round."""
    drawer = prize.associated_drawer
    parts: list[str] = []
    if drawer and normalize_text(drawer) == normalize_text(LI_BIN):
        parts.append("Special rule (Li Bin): only previous winners are excluded; avoidance groups are not applied.")
    else:
        parts.append("Previous winners are excluded.")
        if prize.avoid_groups:
            groups = ", ".join(prize.avoid_groups)
            parts.append(f"Avoidance groups ({groups}) are drawn only after other members.")
    if drawer and normalize_text(drawer) == normalize_text(MA_JIAQI):
        parts.append(
            "Cheng Ru Group protection: if the last two draws by Chen Qixian and Jin Duo "
            "had no Cheng Ru Group members, only Cheng Ru Group members are eligible."
        )
    if drawer:
        parts.append(f"Associated lottery person: {drawer}.")
    return " ".join(parts)


class LotterySystemCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None
        self.lottery_started = False

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def run(self) -> None:
        """Main interactive loop."""
        print(BANNER)
        while True:
            print(MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._load_participants()
            elif choice == "2":
                self._view_groups()
            elif choice == "3":
                self._configure_prizes()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._print_results()
            elif choice == "6":
                self._export_results()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- Participant list -------------------------------------------------

    def _load_participants(self) -> None:
        print("\n1. Built-in default team building list")
        print("2. Upload custom txt list (format: Name,Department Group per line)")
        print("0. Cancel")
        choice = self._ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ").strip('"').strip("'")
            if not path:
                print("Upload cancelled.")
                return
            users, errors = self.list_manager.load_custom_list(path)
            if errors:
                print("Invalid data detected:")
                for error in errors:
                    print(f"  - {error}")
                action = self._ask(
                    "Enter 'r' to remove invalid entries and continue, or 't' to terminate upload: "
                ).lower()
                if action != "r":
                    print("Upload terminated.")
                    return
        else:
            print("Cancelled.")
            return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names detected (repeated entries):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")
            action = self._ask(
                "Enter 'r' to remove duplicates (keep first occurrence), or 't' to terminate upload: "
            ).lower()
            if action != "r":
                print("Upload terminated.")
                return

        if not valid:
            print("No valid participants found. The current list was not changed.")
            return

        self.users = valid
        self.result_manager = ResultManager()
        self.lottery_manager = None
        self.lottery_started = False
        print(f"Loaded {len(valid)} participants.")

    # ----- Groups -----------------------------------------------------------

    def _view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department, count in info.items():
            print(f"  {department}: {count} people")
        print(f"Total groups: {len(info)}, total people: {len(self.users)}")

    # ----- Prizes -----------------------------------------------------------

    def _configure_prizes(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                print("Default prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._set_drawer()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nCurrent prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                  f"Avoid groups: {groups} | Lottery person: {drawer}")

    def _select_prize_index(self) -> int | None:
        self._show_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return None
        text = self._ask("Enter prize serial number: ")
        if not text.isdigit() or not (1 <= int(text) <= len(prizes)):
            print("Invalid serial number.")
            return None
        return int(text) - 1

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Error: quantity must be an integer.")
            return
        groups_text = self._ask("Avoidance groups (comma separated, blank for none): ")
        groups = [group.strip() for group in groups_text.split(",") if group.strip()]
        drawer = self._ask("Associated lottery person (blank for none): ")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            print("Prize added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _set_avoid_groups(self) -> None:
        index = self._select_prize_index()
        if index is None:
            return
        prize = self.prize_manager.get_prizes()[index]
        groups_text = self._ask("Avoidance groups (comma separated, blank to clear): ")
        prize.avoid_groups = [group.strip() for group in groups_text.split(",") if group.strip()]
        print("Avoidance groups updated.")

    def _set_drawer(self) -> None:
        index = self._select_prize_index()
        if index is None:
            return
        prize = self.prize_manager.get_prizes()[index]
        drawer = self._ask("Associated lottery person (blank to clear): ")
        prize.associated_drawer = drawer or None
        print("Lottery person updated.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask(f"Enter new order as serial numbers separated by spaces (1-{len(prizes)}): ")
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            print("Invalid input: use integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
        else:
            print("Invalid order: each prize serial number must appear exactly once.")

    # ----- Lottery ----------------------------------------------------------

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery_started:
            print("The lottery has already been run for this participant list. "
                  "Reload the list to start over.")
            return

        self.lottery_manager = LotteryManager(self.users)
        self.lottery_started = True
        total = len(prizes)
        print(f"\nLottery starts with {total} round(s).")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, total, prize)
        print("\nAll rounds completed.")
        self._print_results()

    def _await_command(self) -> str:
        """Wait for the operator's command. Returns 'draw' or 'terminate'."""
        paused = False
        while True:
            if paused:
                command = self._ask("(paused) type 'continue' or 'terminate': ").lower()
                if command == "continue":
                    paused = False
                    print("Lottery resumed. Press Enter to draw.")
                elif command == "terminate":
                    return "terminate"
                else:
                    print("Lottery is paused. Type 'continue' or 'terminate'.")
                continue

            command = self._ask("Press Enter to draw, or type 'pause' / 'terminate': ").lower()
            if command in ("", "draw"):
                return "draw"
            if command == "pause":
                paused = True
                print("Lottery paused.")
            elif command == "terminate":
                return "terminate"
            elif command == "continue":
                print("Lottery is not paused.")
            else:
                print("Unknown command.")

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        assert self.lottery_manager is not None
        print(f"\n===== Round {index}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {describe_rule(prize)}")

        manager = self.lottery_manager
        manager.begin_round(prize)
        round_winners: list[User] = []
        drawn = 0
        while drawn < prize.quantity:
            action = self._await_command()
            if action == "terminate":
                print("Round terminated; skipping to the next round.")
                break
            print(f"Currently drawing the {ordinal(drawn + 1)} winner...")
            winner = manager.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            drawn += 1
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")
        manager.end_round(prize)

        print(f"\n--- Round {index} results ({len(round_winners)} winner(s)) ---")
        if not round_winners:
            print("No winners in this round.")
        for position, winner in enumerate(round_winners, start=1):
            print(f"  {position}. {winner.name} ({winner.department})")

    # ----- Results ----------------------------------------------------------

    def _print_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners recorded yet.")
            return
        print("\n===== Complete Winner List =====")
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            print(f"\n[{prize_name}]")
            for position, winner in enumerate(winners, start=1):
                print(f"  {position}. {winner.user.name} ({winner.user.department})")

    def _export_results(self) -> None:
        if not self.result_manager.get_all_winners():
            print("No winners to export yet.")
            return
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message if success else message)


def main() -> None:
    """Application entry point."""
    try:
        LotterySystemCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
