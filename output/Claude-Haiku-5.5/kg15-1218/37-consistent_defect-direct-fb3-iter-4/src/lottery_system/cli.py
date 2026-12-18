"""Command-line interaction for the lottery system."""

from lottery_system.models import Prize, sort_prizes_by_level
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    CHENG_RU_GROUP,
    LI_BIN,
    LotteryManager,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(number: int) -> str:
    """Return an English ordinal such as 1st, 2nd, 11th, 23rd."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


def _split_list(text: str) -> list[str]:
    return [part.strip() for part in text.split(",") if part.strip()]


class LotterySystemCLI:
    """Interactive command-line controller."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.lottery_manager: LotteryManager | None = None
        self.users: list = []

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt)

    # ----- top level -----------------------------------------------------
    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building - Smart Lottery System")
        print("=" * 60)

        self.users = self._setup_users()
        if not self.users:
            print("No participants loaded. Exiting.")
            return

        self._show_groups()
        self._setup_prizes()
        self._run_lottery()
        self._show_summary()
        self._export_prompt()
        print("Thank you. Goodbye!")

    # ----- participant list ---------------------------------------------
    def _setup_users(self) -> list:
        while True:
            print("\n[Participant List]")
            print("  1. Load built-in default team building list")
            print("  2. Upload custom txt list (format: Name,Department Group)")
            print("  3. Exit")
            choice = self._ask("Select an option: ").strip()

            if choice == "1":
                users, _ = self.list_manager.load_default_list()
            elif choice == "2":
                users = self._load_custom_users()
                if users is None:
                    continue
            elif choice == "3":
                return []
            else:
                print("Invalid option.")
                continue

            if not users:
                print("No participants found.")
                continue

            valid, duplicates = self.list_manager.validate_users(users)
            if duplicates:
                print(f"{len(duplicates)} duplicate name(s) detected:")
                for user in duplicates:
                    print(f"  - {user.name} ({user.department})")
                action = self._ask(
                    "[K] Keep first occurrence and continue / [T] Terminate upload: "
                ).strip().lower()
                if action != "k":
                    print("Upload terminated.")
                    continue

            if not valid:
                print("No valid participants remain.")
                continue

            print(f"Loaded {len(valid)} participant(s).")
            return valid

    def _load_custom_users(self) -> list | None:
        path = self._ask("Enter the path of the txt file: ").strip().strip('"').strip("'")
        users, errors = self.list_manager.load_custom_list(path)
        if errors:
            print(f"{len(errors)} invalid entry/entries found:")
            for error in errors:
                print(f"  - {error}")
            action = self._ask(
                "[R] Remove invalid data and continue / [T] Terminate upload: "
            ).strip().lower()
            if action != "r":
                print("Upload terminated.")
                return None
        return users

    def _show_groups(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print("\n[Department Groups]")
        for department, count in info.items():
            print(f"  {department}: {count} people")

    def _group_names(self) -> list[str]:
        return list(self.list_manager.get_group_info(self.users).keys())

    # ----- prize configuration ------------------------------------------
    def _setup_prizes(self) -> None:
        while True:
            print("\n[Prize Configuration]")
            print("  1. Load preset prize library")
            print("  2. Add custom prize")
            print("  3. Set avoidance groups / lottery person for a prize")
            print("  4. Reorder prizes")
            print("  5. View prizes")
            print("  6. Finish configuration and start lottery")
            choice = self._ask("Select an option: ").strip()

            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  - {error}")
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._edit_prize_rules()
            elif choice == "4":
                self._reorder_prizes()
            elif choice == "5":
                self._show_prizes()
            elif choice == "6":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize first.")
                    continue
                return
            else:
                print("Invalid option.")

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        quantity_text = self._ask("Quantity: ").strip()
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        groups_text = self._ask(
            f"Avoidance groups, comma-separated (optional). "
            f"Available: {', '.join(self._group_names())}: "
        )
        drawer = self._ask("Associated lottery person (optional): ").strip()
        try:
            self.prize_manager.add_prize(
                name,
                quantity,
                _split_list(groups_text),
                drawer or None,
            )
            print("Prize added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _edit_prize_rules(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        index = self._ask_index("Select prize number: ", len(prizes))
        if index is None:
            return
        prize = prizes[index]
        print("  1. Set avoidance groups")
        print("  2. Set associated lottery person")
        choice = self._ask("Select an option: ").strip()
        if choice == "1":
            groups = _split_list(
                self._ask("Avoidance groups, comma-separated (empty to clear): ")
            )
            ok = self.prize_manager.set_avoid_groups(prize.name, groups)
        elif choice == "2":
            drawer = self._ask("Lottery person (empty to clear): ").strip()
            ok = self.prize_manager.set_associated_drawer(prize.name, drawer or None)
        else:
            print("Invalid option.")
            return
        print("Rule updated." if ok else "Failed to update rule.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("Not enough prizes to reorder.")
            return
        self._show_prizes()
        text = self._ask(
            f"Enter the new order as serial numbers separated by spaces "
            f"(1-{len(prizes)}), e.g. '2 1 3': "
        )
        try:
            order = [int(value) for value in text.split()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order: every serial number must appear exactly once.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\n[Prize List]")
        for index, prize in enumerate(prizes, start=1):
            groups = ", ".join(prize.avoid_groups) or "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {index}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {groups} | Lottery person: {drawer}"
            )

    def _ask_index(self, prompt: str, count: int) -> int | None:
        text = self._ask(prompt).strip()
        try:
            value = int(text)
        except ValueError:
            print("Invalid number.")
            return None
        if 1 <= value <= count:
            return value - 1
        print("Number out of range.")
        return None

    # ----- lottery process ----------------------------------------------
    def _run_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        self.lottery_manager = LotteryManager(self.users)
        print("\n" + "=" * 60)
        print("Lottery begins!")
        print("Commands during draw: [Enter] draw next | pause | terminate")
        print("=" * 60)
        for round_no, prize in enumerate(prizes, start=1):
            print(f"\n##### Round {round_no}/{len(prizes)} #####")
            self._run_round(prize)

    def _run_round(self, prize: Prize) -> None:
        lottery = self.lottery_manager
        fallback = lottery.needs_cheng_ru_fallback(prize)

        print(f"Current prize: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        for line in self._describe_rules(prize, fallback):
            print(f"  {line}")

        lottery.start_round(prize)
        drawn = 0
        while lottery.round_remaining() > 0:
            command = self._ask(
                "Press Enter to draw the next winner (pause / terminate): "
            ).strip().lower()

            if command == "terminate":
                print("Current round terminated.")
                break
            if command == "pause":
                if not self._wait_for_resume():
                    print("Current round terminated.")
                    break
            elif command not in ("", "continue"):
                print("Unknown command. Use Enter, 'pause' or 'terminate'.")
                continue

            winner = lottery.draw_next()
            if winner is None:
                print("No eligible candidates remain for this prize.")
                break

            drawn += 1
            print(f"Currently drawing the {ordinal(drawn)} winner...")
            self.result_manager.add_winner(winner, prize)
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}!"
            )

        round_winners = lottery.finish_round()
        print(f"--- Round result: {prize.name} ---")
        if round_winners:
            for index, user in enumerate(round_winners, start=1):
                print(f"  {index}. {user.name} ({user.department})")
        else:
            print("  No winners in this round.")

    def _wait_for_resume(self) -> bool:
        print("Lottery paused.")
        while True:
            command = self._ask(
                "Type 'continue' to resume or 'terminate' to end this round: "
            ).strip().lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Please type 'continue' or 'terminate'.")

    @staticmethod
    def _describe_rules(prize: Prize, fallback: bool) -> list[str]:
        lines = ["Rule: previous winners are excluded."]
        drawer = prize.associated_drawer or "None"
        lines.append(f"Lottery person: {drawer}")
        is_li_bin = (prize.associated_drawer or "").strip().casefold() == LI_BIN.casefold()
        if fallback:
            lines.append(
                f"Rule: {CHENG_RU_GROUP} protection is active - only "
                f"{CHENG_RU_GROUP} members are eligible this round."
            )
        elif is_li_bin:
            lines.append("Rule: avoidance groups are not applied for this lottery person.")
        elif prize.avoid_groups:
            lines.append(
                f"Rule: members of avoidance groups ({', '.join(prize.avoid_groups)}) "
                f"are drawn only after all other eligible members."
            )
        return lines

    # ----- summary and export -------------------------------------------
    def _show_summary(self) -> None:
        prizes = sort_prizes_by_level(self.prize_manager.get_prizes())
        winners_map = self.result_manager.get_winners_by_prize(prizes)
        print("\n" + "=" * 60)
        print("Final Winner List (by prize level, high to low)")
        print("=" * 60)
        for prize in prizes:
            print(f"\n[{prize.name}]")
            winners = winners_map.get(prize.name, [])
            if not winners:
                print("  (no winners)")
                continue
            for winner in winners:
                print(
                    f"  {winner.win_order}. {winner.user.name} "
                    f"({winner.user.department}) - {prize.name}"
                )

    def _export_prompt(self) -> None:
        choice = self._ask("\nExport the winner list to a CSV-formatted txt file? (y/n): ")
        if choice.strip().lower() != "y":
            return
        prizes = self.prize_manager.get_prizes()
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> None:
    try:
        LotterySystemCLI().run()
    except KeyboardInterrupt:
        print("\nLottery interrupted. Exiting.")
    except EOFError:
        print("\nInput closed. Exiting.")
