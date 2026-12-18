"""Command-line interface controlling the whole lottery process."""

from __future__ import annotations

import sys

from lottery_system.models import DRAWERS, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, Winner

MENU = """
==== Team Building Smart Lottery ====
1. Load participant list
2. View department groups
3. Load preset prizes
4. Add custom prize
5. View prizes
6. Reorder prizes
7. Start lottery
8. View winner list
9. Export winner list
0. Exit
"""


class LotteryApp:
    """Interactive command-line application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.list_loaded = False
        self.lottery: LotteryManager | None = None
        self.lottery_run = False

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return input(prompt).strip()

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            text = self._ask(prompt)
            try:
                value = int(text)
            except ValueError:
                print("Please enter a valid integer.")
                continue
            if value > 0:
                return value
            print("Value must be greater than zero.")

    def _confirm_remove(self, kind: str) -> bool:
        """Ask whether to remove invalid data and continue, or terminate upload."""
        while True:
            answer = self._ask(
                f"Enter 'r' to remove {kind} and continue, or 't' to terminate upload: "
            ).lower()
            if answer == "r":
                return True
            if answer == "t":
                return False
            print("Please enter 'r' or 't'.")

    # --------------------------------------------------------------- list ops
    def load_list(self) -> None:
        print("1. Built-in default team building list")
        print("2. Custom txt file (each line: Name,Department Group)")
        mode = self._ask("Select loading mode: ")
        if mode == "1":
            users, errors = self.list_manager.load_default_list()
        elif mode == "2":
            path = self._ask("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid choice.")
            return

        if errors:
            print(f"Found {len(errors)} invalid entr{'y' if len(errors) == 1 else 'ies'}:")
            for error in errors:
                print(f"  {error}")
            if not self._confirm_remove("invalid data"):
                print("Upload terminated.")
                return

        if not users:
            print("No valid participants found. Upload aborted.")
            return

        valid_users, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"Found {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                print(f"  {user.name} ({user.department})")
            if not self._confirm_remove("duplicate entries"):
                print("Upload terminated.")
                return

        self.users = valid_users
        self.list_loaded = True
        self.lottery_run = False
        print(f"Participant list loaded: {len(self.users)} valid participant(s).")

    def view_groups(self) -> None:
        if not self.list_loaded:
            print("Please load the participant list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} people")

    # ------------------------------------------------------------- prize ops
    def load_default_prizes(self) -> None:
        errors = self.prize_manager.load_default_prizes()
        if errors:
            for error in errors:
                print(error)
        else:
            print("Preset prizes loaded.")

    def add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask_positive_int("Prize quantity: ")

        avoid_groups: list[str] = []
        if self.list_loaded:
            groups = list(self.list_manager.get_group_info(self.users).keys())
            print("Available groups: " + ", ".join(groups))
        text = self._ask("Avoidance groups (comma separated, blank for none): ")
        if text:
            avoid_groups = [item.strip() for item in text.split(",") if item.strip()]

        print("Lottery persons: " + ", ".join(DRAWERS))
        drawer = self._ask("Associated lottery person (blank for none): ") or None

        try:
            self.prize_manager.add_prize(
                name, quantity, avoid_groups=avoid_groups, associated_drawer=drawer
            )
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")
            return
        print(f"Prize '{name.strip()}' added.")

    def view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"{index}. {prize.name} | quantity: {prize.quantity} | "
                f"avoid groups: {avoid} | lottery person: {drawer}"
            )

    def reorder_prizes(self) -> None:
        self.view_prizes()
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            return
        text = self._ask(
            "Enter new round order as serial numbers (e.g. '2 1 3'): "
        )
        tokens = text.replace(",", " ").split()
        try:
            order = [int(token) for token in tokens]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self.view_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # --------------------------------------------------------- lottery flow
    def _ask_draw_command(self) -> str:
        """Ask for the command before a draw. Handles pause/continue/terminate."""
        cmd = self._ask(
            "Press Enter to draw, 'pause' to pause, 'terminate' to end this round: "
        ).lower()
        while cmd == "pause":
            print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
            reply = self._ask("> ").lower()
            if reply == "continue":
                cmd = ""
            elif reply == "terminate":
                cmd = "terminate"
            else:
                print("Please type 'continue' or 'terminate'.")
        return cmd

    def _run_round(self, prize) -> list[Winner]:
        round_winners: list[Winner] = []
        drawn = 0
        while drawn < prize.quantity:
            print(f"Currently drawing the {drawn + 1}th winner...")
            cmd = self._ask_draw_command()
            if cmd == "terminate":
                print("Current round terminated, skipping to the next round.")
                break
            if cmd not in ("", "continue"):
                print("Unknown command.")
                continue

            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize.")
                break
            winner = self.result_manager.add_winner(user, prize)
            round_winners.append(winner)
            drawn += 1
            print(
                f"Congratulations {user.name} ({user.department}) for winning {prize.name}"
            )
        return round_winners

    def start_lottery(self) -> None:
        if not self.list_loaded:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()
        self.lottery_run = True

        total = len(prizes)
        for index, prize in enumerate(prizes, start=1):
            print(f"\n--- Round {index}/{total}: {prize.name} ---")
            print(f"Quantity: {prize.quantity}")
            print(f"Rule: {self.lottery.describe_rule(prize)}")
            round_winners = self._run_round(prize)
            print(f"Results of round {index} (winning order):")
            if not round_winners:
                print("  (no winners)")
            for winner in round_winners:
                print(
                    f"  #{winner.winning_order} {winner.name} ({winner.department}) "
                    f"- {winner.prize_name}"
                )

        print("\n=== Lottery finished. Complete winner list ===")
        self.show_winner_list()

    def show_winner_list(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not self.result_manager.get_all_winners():
            print("No winners yet.")
            return
        for prize_name, winners in self.result_manager.get_winners_by_prize(prizes).items():
            print(f"{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.name} ({winner.department})")

    def export_results(self) -> None:
        if not self.lottery_run:
            print("No lottery has been run yet. Exporting an empty winner list.")
        success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
        print(message)

    # ------------------------------------------------------------------ main
    def run(self) -> None:
        handlers = {
            "1": self.load_list,
            "2": self.view_groups,
            "3": self.load_default_prizes,
            "4": self.add_custom_prize,
            "5": self.view_prizes,
            "6": self.reorder_prizes,
            "7": self.start_lottery,
            "8": self.show_winner_list,
            "9": self.export_results,
        }
        while True:
            print(MENU)
            try:
                choice = self._ask("Select an option: ")
                if choice == "0":
                    print("Goodbye!")
                    return
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option, please try again.")
                    continue
                handler()
            except (EOFError, KeyboardInterrupt):
                print("\nExiting.")
                return


def main() -> int:
    app = LotteryApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
