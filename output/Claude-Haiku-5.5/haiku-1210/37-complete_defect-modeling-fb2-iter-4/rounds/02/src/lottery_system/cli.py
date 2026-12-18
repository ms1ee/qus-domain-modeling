"""Command-line interaction for the team building lottery system."""

from __future__ import annotations

from lottery_system.config import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize, User, same_text
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager


def ordinal(number: int) -> str:
    """Return an English ordinal such as 1st, 2nd, 11th."""
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


class LotteryApp:
    """Interactive console application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt).strip()

    # ----- main menu -----

    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        while True:
            print("\nMain Menu")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Configure prizes")
            print("4. Start lottery")
            print("5. View / export winner list")
            print("0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._load_list_menu()
            elif choice == "2":
                self._view_groups()
            elif choice == "3":
                self._prize_menu()
            elif choice == "4":
                self._start_lottery()
            elif choice == "5":
                self._show_results(self.prize_manager.get_prizes())
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- participant list -----

    def _load_list_menu(self) -> None:
        print("\nLoad Participant List")
        print("1. Load built-in default team building list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        print("0. Back")
        choice = self._ask("Select an option: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._apply_loaded_list(users, errors)
        elif choice == "2":
            path = self._ask("Enter txt file path: ")
            users, errors = self.list_manager.load_custom_list(path)
            self._apply_loaded_list(users, errors)

    def _apply_loaded_list(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        if not errors and not duplicates:
            self.users = valid
            print(f"Loaded {len(valid)} participants.")
            return

        print("\nValidation problems found:")
        for error in errors:
            print(f"  {error}")
        for duplicate in duplicates:
            print(f"  Duplicate Name: {duplicate.name} ({duplicate.department})")
        print(f"Format errors: {len(errors)}, duplicates: {len(duplicates)}, "
              f"valid participants: {len(valid)}")
        print("1. Remove invalid data and keep valid participants")
        print("2. Terminate upload (keep current list)")
        choice = self._ask("Select an option: ")
        if choice == "1":
            if not valid:
                print("No valid participants remain. Upload terminated.")
                return
            self.users = valid
            print(f"Loaded {len(valid)} participants.")
        else:
            print("Upload terminated. Current list unchanged.")

    def _group_names(self) -> list[str]:
        return sorted(self.list_manager.get_group_info(self.users).keys())

    def _view_groups(self) -> None:
        if not self.users:
            print("No participant list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for index, group in enumerate(sorted(info), start=1):
            print(f"{index}. {group}: {info[group]} people")
        print(f"Total participants: {len(self.users)}")

    # ----- prize configuration -----

    def _prize_menu(self) -> None:
        while True:
            print("\nPrize Configuration")
            print("1. Load preset prizes")
            print("2. Add custom prize")
            print("3. Set avoidance groups for a prize")
            print("4. Set lottery person for a prize")
            print("5. Reorder prizes (lottery round sequence)")
            print("6. View prizes")
            print("0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(error)
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._edit_avoid_groups()
            elif choice == "4":
                self._edit_drawer()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                self._print_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option, please try again.")

    def _print_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            print(f"{index}. {self._prize_line(prize)}")

    @staticmethod
    def _prize_line(prize: Prize) -> str:
        groups = ", ".join(prize.avoid_groups) or "None"
        drawer = prize.associated_drawer or "None"
        return (f"{prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {groups}")

    def _select_prize(self) -> Prize | None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return None
        self._print_prizes()
        token = self._ask("Select prize number: ")
        if not token.isdigit() or not (1 <= int(token) <= len(prizes)):
            print("Invalid prize number.")
            return None
        return prizes[int(token) - 1]

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = self._ask("Associated lottery person (blank for none): ") or None
        groups = self._select_groups()
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
        except ValueError as exc:
            print(f"Error: {exc}")
            return
        print(f"Prize added: {self._prize_line(prize)}")

    def _edit_avoid_groups(self) -> None:
        prize = self._select_prize()
        if prize is None:
            return
        prize.avoid_groups = self._select_groups()
        print(f"Avoidance groups updated: {', '.join(prize.avoid_groups) or 'None'}")

    def _edit_drawer(self) -> None:
        prize = self._select_prize()
        if prize is None:
            return
        drawer = self._ask("Lottery person (blank for none): ")
        prize.associated_drawer = drawer or None
        print(f"Lottery person updated: {prize.associated_drawer or 'None'}")

    def _select_groups(self) -> list[str]:
        groups = self._group_names()
        if groups:
            print("Available department groups:")
            for index, group in enumerate(groups, start=1):
                print(f"  {index}. {group}")
            print("Enter group numbers or names separated by commas (blank for none).")
        else:
            print("No participant list loaded; enter group names separated by commas "
                  "(blank for none).")
        raw = self._ask("Avoidance groups: ")
        selected: list[str] = []
        for token in [part.strip() for part in raw.split(",") if part.strip()]:
            if token.isdigit() and groups and 1 <= int(token) <= len(groups):
                group_name = groups[int(token) - 1]
            else:
                group_name = token
            if group_name not in selected:
                selected.append(group_name)
        return selected

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("At least two prizes are required to reorder.")
            return
        self._print_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(token) for token in raw.split()]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("New lottery round order:")
            self._print_prizes()
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # ----- lottery process -----

    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.result_manager.get_winners():
            confirm = self._ask("A previous lottery exists. Clear previous results and "
                                "start a new one? (y/n): ")
            if confirm.lower() != "y":
                return
            self.result_manager = ResultManager()

        lottery = LotteryManager(self.users)
        print("\n=== Lottery Started ===")
        print("Commands during a draw: Enter = draw next, 'pause' = pause, "
              "'terminate' = skip this round")
        for round_number, prize in enumerate(prizes, start=1):
            self._run_round(round_number, prize, lottery)
        print("\n=== All rounds completed ===")
        self._show_results(prizes)

    def _describe_rule(self, prize: Prize, lottery: LotteryManager) -> str:
        drawer = prize.associated_drawer
        if drawer and same_text(drawer, LI_BIN):
            return "Lottery person Li Bin: only previous winners are excluded."
        parts: list[str] = []
        if drawer:
            parts.append(f"lottery person {drawer}")
        parts.append("previous winners are excluded")
        if prize.avoid_groups:
            parts.append("avoid groups: " + ", ".join(prize.avoid_groups))
        if lottery.is_fallback_active(prize):
            parts.append("Cheng Ru Group protection is ACTIVE (only Cheng Ru Group members "
                         "are eligible)")
        elif drawer and same_text(drawer, MA_JIAQI):
            parts.append("Cheng Ru Group protection applies if Chen Qixian and Jin Duo "
                         "draws both miss Cheng Ru Group")
        text = "; ".join(parts)
        return text[0].upper() + text[1:] + "."

    def _run_round(self, round_number: int, prize: Prize, lottery: LotteryManager) -> None:
        print(f"\n--- Round {round_number}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {self._describe_rule(prize, lottery)}")

        round_results = []
        while len(round_results) < prize.quantity:
            command = self._ask(
                "Press Enter to draw the next winner (or type 'pause' / 'terminate'): "
            ).lower()
            if command == "terminate":
                print("Round terminated and skipped.")
                break
            if command == "pause":
                if not self._wait_while_paused():
                    print("Round terminated and skipped.")
                    break
                print("Lottery resumed.")
            elif command:
                print("Unknown command. Press Enter to draw, or type 'pause' or 'terminate'.")
                continue

            position = len(round_results) + 1
            print(f"Currently drawing the {ordinal(position)} winner...")
            winner = lottery.draw_winner(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            result = self.result_manager.add_winner(winner, prize)
            round_results.append(result)
            print(f"Congratulations {winner.name} ({winner.department}) "
                  f"for winning {prize.name}")

        print(f"Round {round_number} results:")
        if not round_results:
            print("  No winners in this round.")
        for result in round_results:
            print(f"  {result.winning_order}. {result.user.name} "
                  f"({result.user.department}) - {prize.name}")

    def _wait_while_paused(self) -> bool:
        print("Lottery paused.")
        while True:
            command = self._ask("Type 'continue' to resume or 'terminate' to skip this round: ")
            command = command.lower()
            if command == "continue":
                return True
            if command == "terminate":
                return False
            print("Please type 'continue' or 'terminate'.")

    # ----- results -----

    def _show_results(self, prizes: list[Prize]) -> None:
        if not prizes:
            print("No prizes configured.")
            return
        by_prize = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Winner List ===")
        for prize in prizes:
            print(f"{prize.name}:")
            winners = by_prize.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(f"  {winner.winning_order}. {winner.user.name} | "
                      f"{winner.user.department} | {prize.name}")

        if not self.result_manager.get_winners():
            return
        choice = self._ask("Export winner list to txt (CSV format)? (y/n): ")
        if choice.lower() == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)


def main() -> int:
    """Program entry point."""
    try:
        LotteryApp().run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting lottery system.")
    return 0
