"""Command-line interface for the lottery system."""
from __future__ import annotations

import re

from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    CHENG_RU_GROUP,
    LI_BIN,
    MA_JIAQI,
    LotteryManager,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

CMD_PAUSE = "pause"
CMD_CONTINUE = "continue"
CMD_TERMINATE = "terminate"
ACTION_DRAW = "draw"
ACTION_TERMINATE = "terminate"


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryApp:
    """Interactive application controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ main loop
    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building - Smart Lottery System")
        print("=" * 60)
        actions = {
            "1": self.load_list_menu,
            "2": self.show_groups,
            "3": self.prize_menu,
            "4": self.start_lottery,
            "5": self.show_results,
            "6": self.export_results,
        }
        while True:
            print(
                "\nMain Menu\n"
                "  1. Load participant list\n"
                "  2. View department groups\n"
                "  3. Configure prizes\n"
                "  4. Start lottery\n"
                "  5. View winner list\n"
                "  6. Export winner list\n"
                "  0. Exit"
            )
            choice = input("Select: ").strip()
            if choice == "0":
                print("Goodbye!")
                break
            action = actions.get(choice)
            if action is None:
                print("Invalid option, please try again.")
                continue
            action()

    # ------------------------------------------------------------- list handling
    def _set_users(self, users: list[User]) -> None:
        self.users = list(users)
        self.lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()

    def load_list_menu(self) -> None:
        print(
            "\nLoad participant list:\n"
            "  1. Built-in default team building list\n"
            "  2. Custom txt file (one 'Name,Department' per line)\n"
            "  0. Back"
        )
        choice = input("Select: ").strip()
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = input("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            return

        if errors:
            print(f"\nVerification found {len(errors)} issue(s):")
            for error in errors:
                print(f"  - {error}")
            if not users:
                print("No valid participants found. Upload terminated.")
                return
            answer = input(
                "Remove the invalid data and continue with valid entries? (y/n): "
            ).strip().lower()
            if answer not in ("y", "yes"):
                print("Upload terminated.")
                return

        self._set_users(users)
        print(f"Loaded {len(users)} valid participant(s).")
        if self.result_manager is not None:
            print("Previous winner records (if any) were cleared for the new list.")

    def show_groups(self) -> None:
        if not self.users:
            print("No participant list loaded. Please load a list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for index, (group, count) in enumerate(info.items(), start=1):
            print(f"  {index}. {group}: {count} people")

    # ------------------------------------------------------------- prize config
    def prize_menu(self) -> None:
        while True:
            print(
                "\nPrize Configuration:\n"
                "  1. Load default prize library\n"
                "  2. Add custom prize\n"
                "  3. View prizes\n"
                "  4. Adjust lottery order\n"
                "  0. Back"
            )
            choice = input("Select: ").strip()
            if choice == "0":
                return
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  - {error}")
                if not errors:
                    print("Default prizes added.")
            elif choice == "2":
                self.add_prize_interactive()
            elif choice == "3":
                self.show_prizes()
            elif choice == "4":
                self.reorder_interactive()
            else:
                print("Invalid option, please try again.")

    def show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrizes (lottery order):")
        for index, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
            drawer = prize.associated_drawer or "none"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {avoid} | Drawer: {drawer}"
            )

    def add_prize_interactive(self) -> None:
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name cannot be empty.")
            return
        try:
            quantity = int(input("Quantity: ").strip())
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = input("Associated lottery person (blank for none): ").strip() or None

        avoid_groups: list[str] = []
        groups = list(self.list_manager.get_group_info(self.users).keys()) if self.users else []
        if groups:
            print("Available groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
            selection = input(
                "Avoid groups (comma-separated numbers or names, blank for none): "
            ).strip()
            for token in [t.strip() for t in selection.split(",") if t.strip()]:
                if token.isdigit() and 1 <= int(token) <= len(groups):
                    avoid_groups.append(groups[int(token) - 1])
                elif token in groups:
                    avoid_groups.append(token)
                else:
                    print(f"  Ignoring unknown group: '{token}'")
        else:
            print("No participant list loaded; no avoidance groups can be selected.")

        try:
            self.prize_manager.add_prize(name, quantity, avoid_groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def reorder_interactive(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes to reorder.")
            return
        self.show_prizes()
        raw = input("Enter new order as serial numbers (e.g. 2 1 3): ").strip()
        tokens = [t for t in re.split(r"[,\s]+", raw) if t]
        try:
            order = [int(t) for t in tokens]
        except ValueError:
            print("Invalid input: serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery order updated.")
        else:
            print("Invalid order: must contain each serial number exactly once.")

    # ------------------------------------------------------------- lottery flow
    @staticmethod
    def _describe_rule(prize: Prize) -> str:
        parts: list[str] = []
        if prize.associated_drawer == LI_BIN:
            parts.append("relaxed rules for Li Bin (group avoidance waived)")
        else:
            parts.append("excludes previous winners")
            if prize.avoid_groups:
                parts.append("avoids groups: " + ", ".join(prize.avoid_groups))
        if prize.associated_drawer == MA_JIAQI:
            parts.append(f"{CHENG_RU_GROUP} protection may apply")
        if prize.associated_drawer:
            parts.append(f"drawer: {prize.associated_drawer}")
        return "; ".join(parts)

    def _await_action(self) -> str:
        """Wait for the operator's command before the next draw."""
        while True:
            cmd = input(
                "[Enter] draw next | 'pause' | 'terminate' (skip round) > "
            ).strip().lower()
            if cmd == "":
                return ACTION_DRAW
            if cmd == CMD_TERMINATE:
                return ACTION_TERMINATE
            if cmd == CMD_PAUSE:
                print("Lottery paused. Type 'continue' to resume or 'terminate' to skip this round.")
                while True:
                    resume = input("[paused] > ").strip().lower()
                    if resume == CMD_CONTINUE:
                        print("Lottery resumed.")
                        return ACTION_DRAW
                    if resume == CMD_TERMINATE:
                        return ACTION_TERMINATE
                    print("Please enter 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _run_round(self, round_no: int, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"\n=== Round {round_no}: {prize.name} ===")
        print(f"Quantity: {prize.quantity} | Rule: {self._describe_rule(prize)}")

        round_winners: list[User] = []
        for position in range(1, prize.quantity + 1):
            if self._await_action() == ACTION_TERMINATE:
                print("Current round terminated. Moving on.")
                break
            print(f"Currently drawing the {ordinal(position)} winner...")
            user = self.lottery.draw_one(prize)
            if user is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(user, prize)
            round_winners.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")

        self.lottery.finish_round(prize)

        print(f"\nRound {round_no} results ({prize.name}):")
        if not round_winners:
            print("  No winners in this round.")
        for index, user in enumerate(round_winners, start=1):
            print(f"  {index}. {user.name} ({user.department})")

    def start_lottery(self) -> None:
        if not self.users or self.lottery is None:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        confirm = input(f"Start lottery with {len(prizes)} round(s)? (y/n): ").strip().lower()
        if confirm not in ("y", "yes"):
            return

        print(
            "\nLottery started. Commands: [Enter] draw next, 'pause' to interrupt, "
            "'continue' to resume, 'terminate' to skip the current round."
        )
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, prize)

        print("\nAll rounds completed.")
        self._print_summary(prizes)

    def _print_summary(self, prizes: list[Prize]) -> None:
        print("\n=== Winner List (by prize level) ===")
        winners_map = self.result_manager.get_winners_by_prize(prizes)
        if not winners_map:
            print("No prizes configured.")
            return
        for prize_name, winners in winners_map.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                print(f"  {index}. {winner.user.name} ({winner.user.department})")

    def show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_summary(prizes)

    def export_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> None:
    app = LotteryApp()
    try:
        app.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting lottery system.")
