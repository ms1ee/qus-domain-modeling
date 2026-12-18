"""Command-line interface for the lottery system."""

from __future__ import annotations

from typing import Callable

from lottery_system.constants import (
    CHENG_RU_GROUP,
    LI_BIN,
    LOTTERY_PERSONS,
    MA_JIAQI,
)
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive console controller."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        self._input = input_func
        self._output = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None
        self.lottery_done = False

    # ----------------------------------------------------------------- helpers
    def _say(self, text: str = "") -> None:
        self._output(text)

    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _choose(self, prompt: str, options: tuple[str, ...]) -> str:
        while True:
            answer = self._ask(prompt)
            if answer in options:
                return answer
            self._say(f"Please enter one of: {', '.join(options)}")

    def _apply_users(self, users: list[User]) -> None:
        self.users = list(users)
        self.lottery = LotteryManager(self.users)
        self.result_manager = ResultManager()
        self.lottery_done = False
        self._say(f"Loaded {len(self.users)} participant(s).")

    # ------------------------------------------------------------------- menus
    def run(self) -> None:
        self._say("=== Company Team Building Smart Lottery System ===")
        while True:
            self._say("\n----- Main Menu -----")
            self._say("1. Load participant list")
            self._say("2. View department groups")
            self._say("3. Prize configuration")
            self._say("4. Start lottery")
            self._say("5. View winner summary")
            self._say("6. Export results to file")
            self._say("0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._menu_load_list()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._menu_prizes()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._show_summary()
            elif choice == "6":
                self._export()
            elif choice == "0":
                self._say("Goodbye!")
                return
            else:
                self._say("Invalid option.")

    # ---------------------------------------------------------- list management
    def _menu_load_list(self) -> None:
        self._say("1. Built-in default team building list")
        self._say("2. Custom txt list (each line: Name,Department Group)")
        self._say("0. Cancel")
        choice = self._choose("Select a list source: ", ("0", "1", "2"))
        if choice == "0":
            return
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        else:
            path = self._ask("Enter the txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)

        if errors:
            self._say(f"Found {len(errors)} invalid entr(ies):")
            for error in errors:
                self._say(f"  {error}")
            action = self._choose(
                "1) Remove invalid data and continue  2) Terminate upload: ",
                ("1", "2"),
            )
            if action == "2":
                self._say("Upload terminated.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            self._say(f"Found {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                self._say(f"  {user.name} ({user.department})")
            action = self._choose(
                "1) Remove duplicates and continue  2) Terminate upload: ",
                ("1", "2"),
            )
            if action == "2":
                self._say("Upload terminated.")
                return

        if not valid:
            self._say("No valid participants were loaded.")
            return
        self._apply_users(valid)

    def _show_groups(self) -> None:
        if not self.users:
            self._say("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._say("Department groups:")
        for department, count in sorted(info.items(), key=lambda kv: (-kv[1], kv[0])):
            self._say(f"  {department}: {count} person(s)")
        self._say(f"Total: {len(self.users)} person(s) in {len(info)} group(s)")

    # ------------------------------------------------------------ prize config
    def _menu_prizes(self) -> None:
        while True:
            self._say("\n----- Prize Configuration -----")
            self._say("1. Show prizes")
            self._say("2. Load default prizes")
            self._say("3. Add custom prize")
            self._say("4. Set avoidance groups for a prize")
            self._say("5. Reorder lottery sequence")
            self._say("0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._show_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        self._say(f"  {error}")
                else:
                    self._say("Default prizes loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._set_avoid_groups()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                self._say("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        self._say("Lottery sequence:")
        for index, prize in enumerate(prizes, start=1):
            self._say(f"  {index}. {self._prize_line(prize)}")

    def _prize_line(self, prize: Prize) -> str:
        groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        drawer = prize.associated_drawer or "none"
        return (
            f"{prize.name} | quantity: {prize.quantity} | "
            f"lottery person: {drawer} | avoid groups: {groups}"
        )

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        while True:
            raw = self._ask("Prize quantity: ")
            if raw.isdigit() and int(raw) > 0:
                quantity = int(raw)
                break
            self._say("Quantity must be a positive integer.")

        self._say("Lottery persons: " + ", ".join(
            f"{i}. {p}" for i, p in enumerate(LOTTERY_PERSONS, start=1)
        ) + ", 0. none")
        drawer_raw = self._ask("Select associated lottery person (number/name, blank for none): ")
        drawer: str | None = None
        if drawer_raw.isdigit() and 1 <= int(drawer_raw) <= len(LOTTERY_PERSONS):
            drawer = LOTTERY_PERSONS[int(drawer_raw) - 1]
        elif drawer_raw and drawer_raw != "0":
            drawer = drawer_raw

        groups_raw = self._ask("Avoidance groups (comma separated, blank for none): ")
        groups = [g for g in groups_raw.split(",") if g.strip()] if groups_raw else []

        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            self._say(f"Cannot add prize: {exc}")
            return
        self._say(f"Prize added: {self._prize_line(prize)}")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        self._show_prizes()
        raw = self._ask("Select prize number: ")
        if not raw.isdigit() or not (1 <= int(raw) <= len(prizes)):
            self._say("Invalid prize number.")
            return
        prize = prizes[int(raw) - 1]
        groups_raw = self._ask("Avoidance groups (comma separated, blank to clear): ")
        groups = [g.strip() for g in groups_raw.split(",") if g.strip()]
        known = {u.department for u in self.users}
        for group in groups:
            if known and group not in known:
                self._say(f"Warning: group '{group}' does not exist in the loaded list.")
        self.prize_manager.set_avoid_groups(prize.name, groups)
        self._say(f"Avoidance groups updated for '{prize.name}'.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("No prizes configured.")
            return
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers (e.g. 3 1 2), blank to keep: ")
        if not raw:
            return
        try:
            order = [int(token) for token in raw.replace(",", " ").split()]
        except ValueError:
            self._say("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._say("Lottery sequence updated.")
            self._show_prizes()
        else:
            self._say("Invalid order: every serial number from 1 to "
                      f"{len(prizes)} must appear exactly once.")

    # --------------------------------------------------------------- lottery
    def _start_lottery(self) -> None:
        if not self.users or self.lottery is None:
            self._say("Load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._say("Configure prizes first.")
            return
        if self.lottery_done:
            self._say("The lottery has already been completed. "
                      "Reload the participant list to start a new lottery.")
            return

        self._say("\n===== Lottery Start =====")
        for index, prize in enumerate(prizes, start=1):
            self._run_round(prize, index, len(prizes))
        self.lottery_done = True
        self._say("\n===== Lottery Finished =====")
        self._show_summary()

    def _run_round(self, prize: Prize, index: int, total: int) -> None:
        assert self.lottery is not None
        self._say(f"\n--- Round {index}/{total}: {prize.name} ---")
        self._say(f"Quantity: {prize.quantity}")
        self._say(f"Rule: {self._describe_rule(prize)}")
        self._say("Commands: [Enter] draw next | pause | terminate")

        round_winners: list[User] = []
        while len(round_winners) < prize.quantity:
            command = self._ask("> ").lower()
            if command == "terminate":
                self._say("Round terminated manually.")
                break
            if command == "pause":
                if not self._wait_while_paused():
                    self._say("Round terminated manually.")
                    break
                continue
            if command == "continue":
                self._say("Lottery is not paused.")
                continue
            if command != "":
                self._say("Unknown command.")
                continue

            position = len(round_winners) + 1
            self._say(f"Currently drawing the {_ordinal(position)} winner...")
            winner = self.lottery.draw_one(prize)
            if winner is None:
                self._say("No eligible candidates remain; this round ends early.")
                break
            round_winners.append(winner)
            self.result_manager.add_winner(winner, prize)
            self._say(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}!"
            )

        self.lottery.end_round(prize)
        self._say(f"--- Round {index} results: {prize.name} ---")
        if round_winners:
            for position, winner in enumerate(round_winners, start=1):
                self._say(f"  {position}. {winner.name} ({winner.department})")
        else:
            self._say("  No winners in this round.")

    def _wait_while_paused(self) -> bool:
        self._say("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("(paused) > ").lower()
            if command == "continue":
                self._say("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            self._say("Only 'continue' or 'terminate' is accepted while paused.")

    def _describe_rule(self, prize: Prize) -> str:
        parts = ["previous winners are excluded"]
        drawer = prize.associated_drawer
        if drawer:
            parts.append(f"lottery person: {drawer}")
        if drawer == LI_BIN:
            parts.append("avoidance groups do not apply")
            return "; ".join(parts)
        if (
            drawer == MA_JIAQI
            and self.lottery is not None
            and self.lottery.is_fallback_active()
        ):
            parts.append(
                f"{CHENG_RU_GROUP} protection active: only {CHENG_RU_GROUP} members eligible"
            )
        if prize.avoid_groups:
            parts.append(
                "avoidance groups (drawn last): " + ", ".join(prize.avoid_groups)
            )
        return "; ".join(parts)

    # --------------------------------------------------------------- results
    def _show_summary(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            self._say("No winners yet.")
            return
        self._say("\n===== Winner List =====")
        for prize_name, winners in grouped.items():
            if not winners:
                continue
            self._say(f"\n[{prize_name}]")
            for winner in winners:
                self._say(
                    f"  {winner.sequence}. {winner.user.name} ({winner.user.department}) "
                    f"- {winner.winning_time.strftime('%Y-%m-%d %H:%M:%S')}"
                )

    def _export(self) -> None:
        prizes = self.prize_manager.get_prizes()
        _, message = self.result_manager.export_to_csv(prizes)
        self._say(message)


def main() -> None:
    cli = LotteryCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting lottery system.")
