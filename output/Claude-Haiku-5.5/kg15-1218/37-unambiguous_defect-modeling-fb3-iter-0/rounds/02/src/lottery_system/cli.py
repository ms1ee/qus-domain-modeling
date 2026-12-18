"""Command-line interaction for the lottery system."""

from __future__ import annotations

from typing import Callable

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner


def ordinal(n: int) -> str:
    """Return the English ordinal for ``n`` (1st, 2nd, 3rd, 11th, ...)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryApp:
    """Interactive command-line controller."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        self._input = input_func
        self._print = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ----------------------------------------------------------------- helpers
    def _ask(self, prompt: str) -> str:
        return self._input(prompt)

    def _say(self, message: str = "") -> None:
        self._print(message)

    # -------------------------------------------------------------- main loop
    def run(self) -> int:
        try:
            self._say("=" * 60)
            self._say("  Company Team Building - Smart Lottery System")
            self._say("=" * 60)
            if not self._setup_member_list():
                self._say("No member list loaded. Exiting.")
                return 0
            while True:
                self._say()
                self._say("Main Menu")
                self._say("  1. View department groups")
                self._say("  2. Prize configuration")
                self._say("  3. Start lottery")
                self._say("  4. Reload member list")
                self._say("  0. Exit")
                choice = self._ask("Select an option: ").strip()
                if choice == "1":
                    self._show_groups()
                elif choice == "2":
                    self._prize_menu()
                elif choice == "3":
                    self._start_lottery()
                elif choice == "4":
                    if not self._setup_member_list():
                        self._say("Member list unchanged.")
                elif choice == "0":
                    self._say("Goodbye!")
                    return 0
                else:
                    self._say("Invalid option, please try again.")
        except (EOFError, KeyboardInterrupt):
            self._say("\nInterrupted. Exiting.")
            return 0

    # ------------------------------------------------------- member list setup
    def _setup_member_list(self) -> bool:
        while True:
            self._say()
            self._say("Select member list source:")
            self._say("  1. Built-in default team building list")
            self._say("  2. Upload custom txt list (format: name,department per line)")
            self._say("  0. Exit")
            choice = self._ask("Select: ").strip()
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
                valid, _ = self.list_manager.validate_users(users)
                self.users = valid
                self._say(f"Loaded {len(self.users)} members from the default list.")
                return True
            if choice == "2":
                if self._load_custom_list():
                    return True
                continue
            if choice == "0":
                return False
            self._say("Invalid option, please try again.")

    def _load_custom_list(self) -> bool:
        path = self._ask("Enter the txt file path (or 'cancel'): ").strip()
        if not path or path.lower() == "cancel":
            self._say("Upload cancelled.")
            return False

        users, errors = self.list_manager.load_custom_list(path)
        valid, duplicates = self.list_manager.validate_users(users)

        if errors:
            self._say("Format problems found:")
            for error in errors:
                self._say(f"  - {error}")
        if duplicates:
            self._say("Duplicate names found (later entries ignored):")
            for user in duplicates:
                self._say(f"  - {user.name} ({user.department})")

        if errors or duplicates:
            choice = self._ask(
                "Remove invalid/duplicate entries and keep the rest? [y = keep valid only / n = terminate upload]: "
            ).strip().lower()
            if choice not in ("y", "yes"):
                self._say("Upload terminated.")
                return False

        if not valid:
            self._say("No valid members found in the file.")
            return False

        self.users = valid
        self._say(f"Loaded {len(self.users)} valid members.")
        return True

    # ----------------------------------------------------------------- groups
    def _show_groups(self) -> None:
        if not self.users:
            self._say("No members loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._say("Department groups:")
        for department, count in info.items():
            self._say(f"  - {department}: {count} people")

    # ---------------------------------------------------------------- prizes
    def _prize_menu(self) -> None:
        while True:
            self._say()
            self._say("Prize Configuration")
            self._say("  1. Load preset prizes")
            self._say("  2. Add custom prize")
            self._say("  3. Reorder prizes")
            self._say("  4. Show prizes")
            self._say("  0. Back")
            choice = self._ask("Select: ").strip()
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        self._say(f"  - {error}")
                else:
                    self._say("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "4":
                self._show_prizes()
            elif choice == "0":
                return
            else:
                self._say("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        self._say("Prize sequence:")
        for index, prize in enumerate(prizes, start=1):
            self._say(f"  {index}. {self._format_prize_line(prize)}")

    @staticmethod
    def _format_prize_line(prize: Prize) -> str:
        groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        drawer = prize.associated_drawer or "none"
        return (
            f"{prize.name} | quantity: {prize.quantity} | "
            f"lottery person: {drawer} | avoid groups: {groups}"
        )

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        if not name:
            self._say("Prize name cannot be empty.")
            return
        quantity_text = self._ask("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._say("Quantity must be a positive integer.")
            return
        groups_text = self._ask("Avoid groups (comma-separated, blank for none): ")
        avoid_groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        drawer = self._ask("Associated lottery person (blank for none): ").strip() or None
        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
        except ValueError as exc:
            self._say(f"Could not add prize: {exc}")
            return
        self._say(f"Prize '{name}' added.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes to reorder.")
            return
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 3 1 2): ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            self._say("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._say("Prize order updated.")
            self._show_prizes()
        else:
            self._say("Invalid order: each current serial number must be used exactly once.")

    # --------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self.users:
            self._say("No members loaded. Load a member list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured. Please configure prizes first.")
            return

        self.result_manager = ResultManager()
        self.lottery = LotteryManager(self.users)
        self._say()
        self._say("=== Lottery started ===")
        self._say("Commands: Enter = draw next winner | pause | continue | terminate")

        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            round_winners = self._run_round(index, total, prize)
            self.lottery.finish_round(prize, [w.user for w in round_winners])
            self._show_round_results(prize, round_winners)

        self._show_summary()
        self._offer_export(prizes)

    def _run_round(self, index: int, total: int, prize: Prize) -> list[Winner]:
        assert self.lottery is not None
        self._say()
        self._say(f"--- Round {index}/{total}: {prize.name} ---")
        self._say(f"Quantity: {prize.quantity}")
        self._say(self.lottery.describe_rule(prize))

        round_winners: list[Winner] = []
        paused = False
        while len(round_winners) < prize.quantity:
            current = len(round_winners) + 1
            if paused:
                prompt = "[PAUSED] Type 'continue' to resume or 'terminate' to end this round: "
            else:
                prompt = (
                    f"Currently drawing the {ordinal(current)} winner. "
                    "Press Enter to draw, 'pause' or 'terminate': "
                )
            command = self._ask(prompt).strip().lower()

            if command == "terminate":
                self._say("Round terminated. Remaining winners for this prize are skipped.")
                break

            if paused:
                if command == "continue":
                    paused = False
                    self._say("Lottery resumed.")
                else:
                    self._say("Lottery is paused. Type 'continue' or 'terminate'.")
                continue

            if command == "pause":
                paused = True
                self._say("Lottery paused.")
                continue
            if command == "continue":
                self._say("Lottery is not paused.")
                continue
            if command != "":
                self._say("Unknown command. Use Enter, 'pause' or 'terminate'.")
                continue

            user = self.lottery.draw_one(prize)
            if user is None:
                self._say("No eligible candidates remain for this prize; the round ends early.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            self._say(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        return round_winners

    def _show_round_results(self, prize: Prize, winners: list[Winner]) -> None:
        self._say(f"Results for {prize.name}:")
        if not winners:
            self._say("  (no winners drawn)")
            return
        for winner in winners:
            self._say(
                f"  {winner.order}. {winner.user.name} ({winner.user.department})"
            )

    def _show_summary(self) -> None:
        winners = self.result_manager.get_sorted_winners()
        self._say()
        self._say("=== Final Winner List (by prize level, then winning order) ===")
        if not winners:
            self._say("No winners were drawn.")
            return
        for winner in winners:
            self._say(
                f"[{winner.prize_name}] {winner.user.name} ({winner.user.department}) "
                f"- winning order #{winner.order}"
            )

    def _offer_export(self, prizes: list[Prize]) -> None:
        choice = self._ask("Export the winner list to a file? [y/n]: ").strip().lower()
        if choice in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(prizes)
            self._say(message)


def main() -> int:
    """Application entry point."""
    return LotteryApp().run()
