"""Command-line interface for the lottery process."""

from lottery_system.constants import (
    FALLBACK_DRAWER,
    GROUP_PROTECTION_TRIGGER_DRAWERS,
    SPECIAL_RULE_DRAWER,
)
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

MAIN_MENU = """
========== Team Building Smart Lottery ==========
1. Manage participant list
2. View department groups
3. Manage prizes
4. Start lottery
5. View winners / export results
0. Exit
================================================"""


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive console application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ----- helpers ------------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    @staticmethod
    def _print(text: str = "") -> None:
        print(text)

    # ----- main loop ----------------------------------------------------
    def run(self) -> None:
        while True:
            self._print(MAIN_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._manage_list()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._manage_prizes()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._show_results()
            elif choice == "0":
                self._print("Goodbye.")
                break
            else:
                self._print("Invalid option, please try again.")

    # ----- participant list --------------------------------------------
    def _manage_list(self) -> None:
        self._print("\n1. Load built-in default list")
        self._print("2. Upload custom txt list (format: Name,Department Group)")
        self._print("0. Back")
        choice = self._ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path (or 'terminate' to cancel): ")
            if path.lower() == "terminate":
                self._print("Upload cancelled.")
                return
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        if errors:
            self._print(f"Found {len(errors)} invalid entr{'y' if len(errors) == 1 else 'ies'}:")
            for error in errors:
                self._print(f"  {error}")
            answer = self._ask(
                "Type 'remove' to drop invalid data and continue, or 'terminate' to abort: "
            ).lower()
            if answer != "remove":
                self._print("Upload terminated.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            self._print(f"Found {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                self._print(f"  {user.name} ({user.department})")
            answer = self._ask(
                "Type 'remove' to keep first occurrences and continue, or 'terminate' to abort: "
            ).lower()
            if answer != "remove":
                self._print("Upload terminated.")
                return

        if not valid:
            self._print("No valid participants loaded.")
            return
        self.users = valid
        self._print(f"Loaded {len(self.users)} participants.")

    def _show_groups(self) -> None:
        if not self.users:
            self._print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._print("\nDepartment groups:")
        for department, count in info.items():
            self._print(f"  {department}: {count}")

    # ----- prizes -------------------------------------------------------
    def _manage_prizes(self) -> None:
        self._print("\n1. Load preset prize library")
        self._print("2. Add custom prize")
        self._print("3. Reorder prizes")
        self._print("4. View prizes")
        self._print("0. Back")
        choice = self._ask("Select: ")
        if choice == "1":
            errors = self.prize_manager.load_default_prizes()
            for error in errors:
                self._print(f"  {error}")
            self._show_prizes()
        elif choice == "2":
            self._add_prize()
        elif choice == "3":
            self._reorder_prizes()
        elif choice == "4":
            self._show_prizes()

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._print("\nLottery sequence:")
        for index, prize in enumerate(prizes, 1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            self._print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {groups}"
            )

    def _add_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._print("Quantity must be a positive integer.")
            return
        groups_text = self._ask("Avoid groups (comma-separated, blank for none): ")
        groups = [group.strip() for group in groups_text.split(",") if group.strip()]
        drawer = self._ask("Associated lottery person (blank for none): ")
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
        except ValueError as exc:
            self._print(f"Cannot add prize: {exc}")
            return
        self._print("Prize added.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._show_prizes()
        text = self._ask(
            "Enter new order as serial numbers separated by spaces (e.g. '2 1 3'): "
        )
        try:
            order = [int(token) for token in text.split()]
        except ValueError:
            self._print("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Prize order updated.")
            self._show_prizes()
        else:
            self._print("Invalid order: each serial number must be used exactly once.")

    # ----- lottery process ---------------------------------------------
    def _start_lottery(self) -> None:
        if not self.users:
            self._print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("Please configure prizes first.")
            return

        self.lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()
        total = len(prizes)
        for index, prize in enumerate(prizes, 1):
            self._print(f"\n----- Round {index}/{total} -----")
            self._run_round(prize)

        self._print("\nAll rounds completed.")
        self._print_winner_list(prizes)

    def _describe_rule(self, prize: Prize) -> str:
        assert self.lottery is not None
        drawer = prize.associated_drawer or "none"
        if self.lottery.is_special_rule(prize):
            return (
                f"Lottery person {SPECIAL_RULE_DRAWER}: only previous winners are excluded; "
                "avoid groups are not applied."
            )
        if self.lottery.is_fallback_active(prize):
            return (
                f"Lottery person {FALLBACK_DRAWER}: Cheng Ru Group protection is active; "
                "only Cheng Ru Group members are eligible (avoid groups overridden); "
                "previous winners are excluded."
            )
        parts = [f"Lottery person: {drawer}", "previous winners are excluded"]
        if prize.avoid_groups:
            parts.append("avoid groups: " + ", ".join(prize.avoid_groups))
        else:
            parts.append("no avoid groups")
        if any(
            prize.associated_drawer and prize.associated_drawer.casefold() == name.casefold()
            for name in GROUP_PROTECTION_TRIGGER_DRAWERS
        ):
            parts.append("feeds Cheng Ru Group protection check")
        return "; ".join(parts) + "."

    def _run_round(self, prize: Prize) -> None:
        assert self.lottery is not None
        self._print(
            f"Prize: {prize.name} | Quantity: {prize.quantity}\n"
            f"Rule: {self._describe_rule(prize)}"
        )
        self._print(
            "Commands at each draw: Enter = draw, 'pause' = interrupt, "
            "'terminate' = end this round."
        )

        round_winners: list[User] = []
        n = 1
        while n <= prize.quantity:
            self._print(f"Currently drawing the {_ordinal(n)} winner...")
            command = self._ask("> ").lower()

            if command == "pause":
                self._print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                terminated = False
                while True:
                    resume = self._ask("paused> ").lower()
                    if resume == "continue":
                        self._print("Lottery resumed.")
                        break
                    if resume == "terminate":
                        terminated = True
                        break
                    self._print("Unknown command. Use 'continue' or 'terminate'.")
                if terminated:
                    self._print("Round terminated by operator.")
                    break
                continue

            if command == "terminate":
                self._print("Round terminated by operator.")
                break

            if command:
                self._print("Unknown command. Press Enter to draw, or use 'pause' / 'terminate'.")
                continue

            user = self.lottery.draw_next(prize)
            if user is None:
                self._print("No eligible candidates remain for this prize; round ends.")
                break

            round_winners.append(user)
            self.result_manager.add_winner(user, prize)
            self._print(
                f"Congratulations {user.name} ({user.department}) for winning {prize.name}"
            )
            n += 1

        self.lottery.record_round(prize, round_winners)

        self._print(f"\nRound results for {prize.name}:")
        if not round_winners:
            self._print("  (no winners)")
        for position, user in enumerate(round_winners, 1):
            self._print(f"  {position}. {user.name} ({user.department})")

    def _print_winner_list(self, prizes: list[Prize]) -> None:
        grouped = self.result_manager.get_winners_by_prize(prizes)
        self._print("\n========== Complete Winner List ==========")
        for prize in prizes:
            self._print(f"{prize.name}:")
            winners = grouped.get(prize.name, [])
            if not winners:
                self._print("  (no winners)")
            for winner in winners:
                self._print(f"  - {winner.user.name} | {winner.user.department}")
        self._print("==========================================")

    # ----- results ------------------------------------------------------
    def _show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not self.result_manager.get_all_winners():
            self._print("No results yet.")
            return
        self._print_winner_list(prizes)
        answer = self._ask("Export results to txt file? (y/n): ").lower()
        if answer == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            self._print(message)


def main() -> None:
    cli = LotteryCLI()
    try:
        cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
