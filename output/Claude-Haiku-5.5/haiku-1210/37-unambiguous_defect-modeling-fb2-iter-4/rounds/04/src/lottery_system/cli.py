"""Command-line interaction for the team building lottery."""

from __future__ import annotations

from lottery_system.config import CHENG_RU_GROUP, CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User, normalize_text
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager, sort_by_level
from lottery_system.services.result_manager import ResultManager

MAIN_MENU = """
==== Team Building Smart Lottery ====
1. Load participant list
2. View department groups
3. Prize configuration
4. Start lottery
5. View winner summary
6. Export results to txt
0. Exit
"""

PRIZE_MENU = """
-- Prize configuration --
1. Load default prize library
2. Add custom prize
3. View prize list
4. Reorder prizes
0. Back
"""


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def describe_rules(prize: Prize, lottery: LotteryManager) -> str:
    parts: list[str] = []
    if prize.avoid_groups:
        parts.append("Avoid groups: " + ", ".join(prize.avoid_groups))
    else:
        parts.append("No avoidance groups")
    parts.append("previous winners excluded")
    drawer = normalize_text(prize.associated_drawer or "")
    if drawer == normalize_text(LI_BIN):
        parts.append("special rule (Li Bin): relaxed filtering, avoidance groups ignored")
    elif drawer == normalize_text(MA_JIAQI):
        status = "ACTIVE" if lottery.is_cheng_ru_protection_active(prize) else "inactive"
        parts.append(
            f"fallback rule (Ma Jiaqi): Cheng Ru Group protection {status} "
            "(triggers when the last two draws by Chen Qixian and Jin Duo had no Cheng Ru Group winner)"
        )
    return "; ".join(parts)


class LotterySystemCLI:
    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.result_manager = ResultManager()
        self.lottery_manager: LotteryManager | None = None
        self.last_prizes: list[Prize] = []

    # ----- helpers -----
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    # ----- main loop -----
    def run(self) -> None:
        while True:
            print(MAIN_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self.load_participants()
            elif choice == "2":
                self.view_groups()
            elif choice == "3":
                self.prize_menu()
            elif choice == "4":
                self.start_lottery()
            elif choice == "5":
                self.print_summary()
            elif choice == "6":
                self.export_results()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid option, please try again.")

    # ----- list management -----
    def load_participants(self) -> None:
        print("1) Built-in default list")
        print("2) Custom txt file (format per line: name,department)")
        choice = self._ask("Select load mode: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid choice.")
            return

        for error in errors:
            print(error)

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names found (only the first occurrence is kept):")
            for user in duplicates:
                print(f"  Duplicate: {user.name} ({user.department})")

        if errors or duplicates:
            action = self._ask(
                "Issues found. Enter 'r' to remove invalid data and continue, "
                "or 't' to terminate upload: "
            ).lower()
            if action != "r":
                print("Upload terminated. Previous list kept.")
                return

        if not valid:
            print("No valid participants; list not loaded.")
            return
        self.users = valid
        print(f"Loaded {len(valid)} participants.")

    def view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for group, count in sorted(info.items()):
            print(f"  {group}: {count} people")

    # ----- prize configuration -----
    def prize_menu(self) -> None:
        while True:
            print(PRIZE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                print("Default prize library loaded.")
            elif choice == "2":
                self.add_custom_prize()
            elif choice == "3":
                self.view_prizes()
            elif choice == "4":
                self.reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        try:
            quantity = int(self._ask("Quantity: "))
        except ValueError:
            print("Quantity must be an integer.")
            return
        groups = self._group_names()
        if groups:
            print("Available groups: " + ", ".join(groups))
        groups_text = self._ask("Avoid groups (comma separated, empty for none): ")
        avoid = [g for g in groups_text.split(",") if g.strip()]
        drawer = self._ask("Associated lottery person (empty for none): ")
        try:
            self.prize_manager.add_prize(name, quantity, avoid, drawer or None)
            print("Prize added.")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Current lottery order:")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                  f"avoid: {avoid} | drawer: {drawer}")

    def reorder_prizes(self) -> None:
        self.view_prizes()
        if not self.prize_manager.get_prizes():
            return
        text = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            print("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self.view_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ----- lottery process -----
    def start_lottery(self) -> None:
        if not self.users:
            print("Load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Configure prizes first.")
            return

        self.lottery_manager = LotteryManager(self.users)
        self.result_manager = ResultManager()
        self.last_prizes = prizes
        print("\nLottery started.")

        for number, prize in enumerate(prizes, start=1):
            self._run_round(number, len(prizes), prize)

        print("\nAll rounds completed.")
        self.print_summary()

    def _await_action(self) -> str:
        """Return 'draw' or 'terminate' after handling pause/continue commands."""
        while True:
            command = self._ask("Press Enter to draw, or type 'pause' / 'terminate': ").lower()
            if command in ("", "continue"):
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self._ask("> ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if resume == "terminate":
                        return "terminate"
                    print("Unknown command. Use 'continue' or 'terminate'.")
            print("Unknown command.")

    def _run_round(self, number: int, total: int, prize: Prize) -> None:
        assert self.lottery_manager is not None
        print(f"\n=== Round {number}/{total}: {prize.name} ===")
        print(f"Quantity: {prize.quantity}")
        print(f"Drawer: {prize.associated_drawer or 'None'}")
        print(f"Rules: {describe_rules(prize, self.lottery_manager)}")

        winners: list[User] = []
        terminated = False
        for position in range(1, prize.quantity + 1):
            print(f"Currently drawing the {ordinal(position)} winner...")
            if self._await_action() == "terminate":
                terminated = True
                break
            user = self.lottery_manager.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize; round ends early.")
                break
            self.result_manager.add_winner(user, prize)
            winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        self.lottery_manager.finish_round(prize, winners)
        if terminated:
            print("Round terminated by operator; remaining draws skipped.")
        print(f"Round finished: {len(winners)}/{prize.quantity} winners drawn.")

    # ----- results -----
    def print_summary(self) -> None:
        if not self.last_prizes:
            print("No lottery results yet.")
            return
        sorted_prizes = sort_by_level(self.last_prizes)
        grouped = self.result_manager.get_winners_by_prize(sorted_prizes)
        print("\n=== Winner Summary ===")
        for prize in sorted_prizes:
            winners = grouped.get(prize.name, [])
            print(f"\n{prize.name} ({len(winners)}/{prize.quantity})")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.winning_order}. {winner.user.name} "
                      f"({winner.user.department}) - {prize.name}")

    def export_results(self) -> None:
        if not self.last_prizes:
            print("No lottery results to export.")
            return
        _, message = self._export_and_report()
        print(message)

    def _export_and_report(self) -> tuple[bool, str]:
        return self.result_manager.export_to_csv(self.last_prizes)


def main() -> int:
    cli = LotterySystemCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExited.")
    return 0
