"""Command-line interface for the smart lottery system."""

from __future__ import annotations

from typing import Callable

from lottery_system.defaults import LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import Winner
from lottery_system.utils import normalize, ordinal, prize_level_rank, same_name


class LotteryCLI:
    """Interactive command-line controller."""

    MENU = (
        "\n========== Team Building Smart Lottery ==========\n"
        "1. Load default team building list\n"
        "2. Upload custom txt list\n"
        "3. View department groups\n"
        "4. Prize configuration\n"
        "5. Start lottery\n"
        "6. View winner summary\n"
        "7. Export winner list\n"
        "0. Exit"
    )

    PRIZE_MENU = (
        "\n--- Prize Configuration ---\n"
        "1. Load preset prizes\n"
        "2. Add custom prize\n"
        "3. View prizes\n"
        "4. Reorder prizes\n"
        "0. Back"
    )

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[..., None] = print,
    ) -> None:
        self._input = input_func
        self._print = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users: list[User] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _ordered_prizes(self, prizes: list[Prize]) -> list[Prize]:
        indexed = sorted(
            enumerate(prizes),
            key=lambda pair: (prize_level_rank(pair[1].name), pair[0]),
        )
        return [prize for _, prize in indexed]

    # --------------------------------------------------------------- main loop
    def run(self) -> None:
        self._print("Welcome to the Smart Lottery System.")
        while True:
            self._print(self.MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._load_default_list()
            elif choice == "2":
                self._load_custom_list()
            elif choice == "3":
                self._show_groups()
            elif choice == "4":
                self._prize_menu()
            elif choice == "5":
                self._start_lottery()
            elif choice == "6":
                self._show_summary()
            elif choice == "7":
                self._export_results()
            elif choice == "0":
                self._print("Goodbye!")
                return
            else:
                self._print("Invalid option, please try again.")

    # ------------------------------------------------------------ list module
    def _load_default_list(self) -> None:
        users, errors = self.list_manager.load_default_list()
        self._accept_list(users, errors)

    def _load_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt file (one 'Name,Department' per line): ")
        if not path:
            self._print("No file path entered.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        self._accept_list(users, errors)

    def _accept_list(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self._commit_users(valid)
            return

        self._print(
            f"Verification found {len(errors)} format error(s) and "
            f"{len(duplicates)} duplicate name(s):"
        )
        for error in errors:
            self._print(f"  {error}")
        for dup in duplicates:
            self._print(f"  Duplicate Name: {dup.name} ({dup.department})")

        choice = self._ask(
            "Type 'r' to remove invalid data and continue, or 't' to terminate the upload: "
        ).lower()
        if choice == "r":
            if not valid:
                self._print("No valid data remains. The list was not loaded.")
                return
            self._commit_users(valid)
        else:
            self._print("Upload terminated. The previous list is kept.")

    def _commit_users(self, users: list[User]) -> None:
        self.users = list(users)
        self.lottery = None
        self._print(f"Loaded {len(self.users)} valid participant(s).")
        self._show_groups()

    def _show_groups(self) -> None:
        if not self.users:
            self._print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        self._print("\nDepartment groups:")
        for index, (department, count) in enumerate(info.items(), 1):
            self._print(f"  {index}. {department}: {count} people")
        self._print(f"Total: {len(self.users)} people in {len(info)} group(s).")

    # ----------------------------------------------------------- prize module
    def _prize_menu(self) -> None:
        while True:
            self._print(self.PRIZE_MENU)
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        self._print(f"  {error}")
                else:
                    self._print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                self._print("Invalid option, please try again.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured.")
            return
        self._print("\nPrize sequence:")
        for index, prize in enumerate(prizes, 1):
            groups = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            self._print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Associated person: {drawer}"
            )

    def _select_groups(self) -> list[str]:
        if not self.users:
            self._print("No participant list loaded, so no avoidance groups are available.")
            return []
        groups = list(self.list_manager.get_group_info(self.users).keys())
        self._print("Available department groups:")
        for index, group in enumerate(groups, 1):
            self._print(f"  {index}. {group}")
        raw = self._ask("Enter avoidance group numbers separated by commas (blank for none): ")
        if not raw:
            return []
        selected: list[str] = []
        for token in raw.split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                selected.append(groups[int(token) - 1])
            else:
                self._print(f"  Ignoring invalid group selection: {token}")
        return list(dict.fromkeys(selected))

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            self._print("Quantity must be an integer.")
            return
        groups = self._select_groups()
        drawer = self._ask("Associated lottery person (leave blank for none): ") or None
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            self._print(f"Cannot add prize: {exc}")
            return
        self._print("Prize added.")

    def _reorder_prizes(self) -> None:
        if not self.prize_manager.get_prizes():
            self._print("No prizes configured.")
            return
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            self._print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            self._print("Prize order updated.")
            self._show_prizes()
        else:
            self._print("Invalid order: each serial number must be used exactly once.")

    # -------------------------------------------------------- lottery control
    def _describe_rules(self, prize: Prize) -> list[str]:
        rules = ["Previous winners are excluded."]
        if same_name(prize.associated_drawer, LI_BIN):
            rules.append("Special rule for Li Bin: avoidance groups are NOT applied.")
        elif prize.avoid_groups:
            rules.append(
                "Members of avoidance group(s) excluded: " + ", ".join(prize.avoid_groups) + "."
            )
        else:
            rules.append("No avoidance groups configured.")
        if same_name(prize.associated_drawer, MA_JIAQI):
            rules.append(
                "Cheng Ru Group protection: if the last two results of Chen Qixian and Jin Duo "
                "both contain no Cheng Ru Group members, only Cheng Ru Group members are eligible."
            )
        return rules

    def _wait_while_paused(self) -> str:
        self._print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("> ").lower()
            if command == "continue":
                self._print("Lottery resumed.")
                return "continue"
            if command == "terminate":
                return "terminate"
            self._print("Please type 'continue' or 'terminate'.")

    def _run_round(self, index: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        self._print(f"\n===== Round {index}/{total}: {prize.name} =====")
        self._print(f"Quantity: {prize.quantity}")
        self._print("Rules:")
        for rule in self._describe_rules(prize):
            self._print(f"  - {rule}")

        round_winners: list[Winner] = []
        terminated = False
        while len(round_winners) < prize.quantity:
            pool_size = len(self.lottery.get_eligible_pool(prize))
            if pool_size == 0:
                self._print("No eligible participants remain for this prize. Round ends.")
                break

            command = self._ask(
                f"Press Enter to draw ({pool_size} eligible), or type 'pause' / 'terminate': "
            ).lower()
            if command == "terminate":
                self._print("Round terminated by operator.")
                terminated = True
                break
            if command == "pause":
                if self._wait_while_paused() == "terminate":
                    self._print("Round terminated by operator.")
                    terminated = True
                    break
            elif command != "":
                self._print("Unknown command. Press Enter to draw, or type 'pause' / 'terminate'.")
                continue

            winner = self.lottery.draw_one(prize)
            if winner is None:
                self._print("No eligible participants remain for this prize. Round ends.")
                break
            round_winners.append(winner)
            self._print(f"Currently drawing the {ordinal(len(round_winners))} winner...")
            self._print(
                f"Congratulations {winner.user.name} ({winner.user.department}) "
                f"for winning {prize.name}!"
            )

        self.lottery.record_round(prize, round_winners)

        self._print(
            f"\nRound {index} results ({len(round_winners)} of {prize.quantity} drawn):"
        )
        if not round_winners:
            self._print("  (no winners in this round)")
        for position, winner in enumerate(round_winners, 1):
            self._print(f"  {position}. {winner.user.name} ({winner.user.department})")
        if terminated:
            self._print("This round was ended early.")

    def _start_lottery(self) -> None:
        if not self.users:
            self._print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("Please configure prizes first.")
            return
        if self.lottery is not None and self.lottery.result_manager.get_all_winners():
            confirm = self._ask("A lottery has already run. Reset results and start again? (yes/no): ")
            if normalize(confirm) not in ("yes", "y"):
                self._print("Lottery start cancelled.")
                return

        self.lottery = LotteryManager(self.users)
        self._print("\nLottery started!")
        ordered = prizes
        total = len(ordered)
        for index, prize in enumerate(ordered, 1):
            self._run_round(index, total, prize)
        self._print("\nAll lottery rounds completed.")
        self._show_summary()

    # ---------------------------------------------------------- results module
    def _show_summary(self) -> None:
        if self.lottery is None:
            self._print("No lottery has been run yet.")
            return
        prizes = self.prize_manager.get_prizes()
        by_prize = self.lottery.result_manager.get_winners_by_prize(prizes)
        if not any(by_prize.values()):
            self._print("No winners yet.")
            return
        self._print("\n========== Winner List ==========")
        for prize in self._ordered_prizes(prizes):
            winners = by_prize.get(prize.name, [])
            self._print(f"\n{prize.name}:")
            if not winners:
                self._print("  (no winners)")
            for winner in winners:
                self._print(
                    f"  {winner.sequence}. {winner.user.name} ({winner.user.department})"
                )

    def _export_results(self) -> None:
        if self.lottery is None:
            self._print("No lottery results to export.")
            return
        success, message = self.lottery.result_manager.export_to_csv(
            self.prize_manager.get_prizes()
        )
        self._print(message)


def main() -> None:
    """Run the interactive lottery program."""
    cli = LotteryCLI()
    try:
        cli.run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting the lottery system.")
