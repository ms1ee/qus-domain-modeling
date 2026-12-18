"""Command-line interface controlling list setup, prize setup and lottery process."""

from __future__ import annotations

from lottery_system.models import (
    LI_BIN,
    MA_JIAQI,
    Prize,
    User,
    normalize,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


BANNER = """
=====================================================
     Team Building Smart Lottery System
=====================================================
"""

PRIZE_MENU = """
Commands:
  default  - load the preset prize library
  add      - add a custom prize
  avoid    - set avoidance groups for a prize
  show     - show configured prizes
  order    - reorder lottery sequence
  groups   - show department groups
  start    - start the lottery
  quit     - exit
"""


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def _same(a: str | None, b: str) -> bool:
    return a is not None and normalize(a) == normalize(b)


def describe_rule(prize: Prize, lottery: LotteryManager) -> str:
    parts: list[str] = []
    if _same(prize.associated_drawer, LI_BIN):
        parts.append(
            "Special rule (Li Bin): only previous winners are excluded; "
            "avoidance groups are not applied."
        )
    else:
        if prize.avoid_groups:
            parts.append(
                "Avoidance groups (drawn after other members): "
                + ", ".join(prize.avoid_groups)
            )
        else:
            parts.append("No avoidance groups.")
        if _same(prize.associated_drawer, MA_JIAQI) and lottery.is_protection_active(prize):
            parts.append(
                "Cheng Ru group protection ACTIVE: only Cheng Ru Group members are eligible."
            )
    parts.append("Previous winners are always excluded.")
    return " ".join(parts)


class LotterySystemCLI:
    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    # ------------------------------------------------------------------ setup
    def run(self) -> int:
        print(BANNER)
        if not self._setup_list():
            print("Exiting.")
            return 0
        self._show_groups()
        self._prize_menu()
        print("Goodbye.")
        return 0

    def _setup_list(self) -> bool:
        while True:
            print("\nParticipant list:")
            print("  1 - Load built-in default team building list")
            print("  2 - Upload custom txt list (format: Name,Department Group)")
            print("  q - Quit")
            choice = self._ask("Select: ").lower()

            if choice == "q":
                return False

            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter txt file path: ")
                users, errors = self.list_manager.load_custom_list(path)
                if errors:
                    print(f"\n{len(errors)} problem(s) found:")
                    for error in errors:
                        print(f"  - {error}")
                    print(f"  {len(users)} valid record(s) parsed.")
                    answer = self._ask(
                        "Enter 'r' to remove invalid data and continue, "
                        "'q' to terminate upload: "
                    ).lower()
                    if answer != "r":
                        print("Upload terminated.")
                        continue
            else:
                print("Invalid selection.")
                continue

            if not users:
                print("No valid users found. Please try again.")
                continue

            valid, duplicates = self.list_manager.validate_users(users)
            if duplicates:
                print(f"\n{len(duplicates)} duplicate name(s) found:")
                for dup in duplicates:
                    print(f"  - {dup.name} ({dup.department})")
                answer = self._ask(
                    "Enter 'r' to remove duplicates and continue, "
                    "'q' to terminate upload: "
                ).lower()
                if answer != "r":
                    print("Upload terminated.")
                    continue

            if not valid:
                print("No valid users remain. Please try again.")
                continue

            self.users = valid
            print(f"\nLoaded {len(self.users)} participant(s).")
            return True

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department, count in info.items():
            print(f"  - {department}: {count} people")

    # ----------------------------------------------------------------- prizes
    def _prize_menu(self) -> None:
        while True:
            print(PRIZE_MENU)
            command = self._ask("> ").lower()
            if command == "default":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                print("Default prize library loaded.")
            elif command == "add":
                self._add_prize()
            elif command == "avoid":
                self._set_avoid()
            elif command == "show":
                self._show_prizes()
            elif command == "order":
                self._reorder()
            elif command == "groups":
                self._show_groups()
            elif command == "start":
                if not self.prize_manager.get_prizes():
                    print("No prizes configured. Load defaults or add a prize first.")
                    continue
                self._run_lottery()
                return
            elif command == "quit":
                return
            else:
                print("Unknown command.")

    def _add_prize(self) -> None:
        name = self._ask("Prize name: ")
        try:
            quantity = int(self._ask("Quantity: "))
        except ValueError:
            print("Quantity must be a positive integer.")
            return
        drawer = self._ask("Associated lottery person (blank for none): ")
        groups_text = self._ask("Avoidance groups, comma-separated (blank for none): ")
        groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer or None)
            print(f"Prize '{name.strip()}' added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _set_avoid(self) -> None:
        self._show_prizes()
        try:
            position = int(self._ask("Prize serial number: "))
        except ValueError:
            print("Invalid serial number.")
            return
        groups_text = self._ask("Avoidance groups, comma-separated (blank to clear): ")
        groups = [g.strip() for g in groups_text.split(",") if g.strip()]
        if self.prize_manager.set_avoid_groups(position, groups):
            print("Avoidance groups updated.")
        else:
            print("Serial number out of range.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nLottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "-"
            avoid = ", ".join(prize.avoid_groups) or "-"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Drawer: {drawer} | Avoid: {avoid}"
            )

    def _reorder(self) -> None:
        self._show_prizes()
        raw = self._ask("New order as serial numbers (e.g. 3 1 2): ")
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            print("Order must contain only serial numbers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ---------------------------------------------------------------- lottery
    def _run_lottery(self) -> None:
        self.lottery = LotteryManager(self.users)
        prizes = self.prize_manager.get_prizes()
        total = len(prizes)
        print("\n##### Lottery begins #####")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(index, total, prize)
        print("\n##### Lottery finished #####")
        self._show_summary()

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        print(f"\n=== Round {index}/{total}: {prize.name} | Quantity: {prize.quantity} ===")
        print("Rule: " + describe_rule(prize, self.lottery))

        round_winners = []
        for k in range(1, prize.quantity + 1):
            if not self.lottery.has_eligible(prize):
                print("No eligible candidates remain for this prize. Round ends.")
                break
            print(f"Currently drawing the {ordinal(k)} winner...")
            winner = self.lottery.draw(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            record = self.result_manager.add_winner(winner, prize)
            round_winners.append(record)
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}!"
            )

            if k == prize.quantity:
                break
            if self._control_prompt() == "terminate":
                print("Round terminated manually.")
                break

        print(f"\nRound results for {prize.name}:")
        if not round_winners:
            print("  (no winners)")
        for position, record in enumerate(round_winners, start=1):
            print(f"  {position}. {record.user.name} ({record.user.department})")

    def _control_prompt(self) -> str:
        """Returns 'next' to continue drawing or 'terminate' to end the round."""
        while True:
            command = self._ask("[Enter] next | 'pause' | 'terminate' > ").lower()
            if command in ("", "next", "continue"):
                return "next"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    resume = self._ask("paused > ").lower()
                    if resume == "continue":
                        print("Lottery resumed.")
                        return "next"
                    if resume == "terminate":
                        return "terminate"
                    print("Please type 'continue' or 'terminate'.")
            print("Unknown command. Press Enter to continue, or type 'pause' / 'terminate'.")

    def _show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n########## Winner list ##########")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.sequence}. {winner.user.name} ({winner.user.department}) "
                    f"- {winner.won_at}"
                )
        answer = self._ask("\nExport the winner list to file? (y/n): ").lower()
        if answer in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main() -> int:
    cli = LotterySystemCLI()
    try:
        return cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nInterrupted. Exiting.")
        return 130
