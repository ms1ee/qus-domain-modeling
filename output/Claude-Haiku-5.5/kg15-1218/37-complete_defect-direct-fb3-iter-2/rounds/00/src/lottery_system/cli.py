"""Command-line interface for the lottery process."""
from __future__ import annotations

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


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return input(prompt).strip()

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt)
            if raw.isdigit() and int(raw) > 0:
                return int(raw)
            print("Please enter a positive whole number.")

    def _ask_index(self, prompt: str, count: int) -> int | None:
        """Ask for a 1-based serial number. Returns 0-based index, or None to cancel."""
        while True:
            raw = self._ask(prompt)
            if raw == "0" or raw == "":
                return None
            if raw.isdigit() and 1 <= int(raw) <= count:
                return int(raw) - 1
            print(f"Please enter a number between 1 and {count} (0 to cancel).")

    def _group_names(self) -> list[str]:
        if not self.users:
            return []
        return list(self.list_manager.get_group_info(self.users).keys())

    def _select_groups(self) -> list[str]:
        groups = self._group_names()
        if not groups:
            print("No list loaded; no avoidance groups can be selected (none applied).")
            return []
        print("Available department groups:")
        for i, group in enumerate(groups, 1):
            print(f"  {i}. {group}")
        raw = self._ask("Select avoid groups by number (comma-separated, Enter for none): ")
        selected: list[str] = []
        for token in raw.split(","):
            token = token.strip()
            if not token:
                continue
            if token.isdigit() and 1 <= int(token) <= len(groups):
                selected.append(groups[int(token) - 1])
            else:
                print(f"Ignored invalid selection: '{token}'")
        return list(dict.fromkeys(selected))

    # --------------------------------------------------------------- main menu
    def run(self) -> None:
        print("=== Company Team Building Smart Lottery System ===")
        try:
            while True:
                self._print_main_menu()
                choice = self._ask("Select an option: ")
                if choice == "1":
                    self._manage_list()
                elif choice == "2":
                    self._show_groups()
                elif choice == "3":
                    self._manage_prizes()
                elif choice == "4":
                    self._run_lottery()
                elif choice == "5":
                    self._show_results()
                elif choice == "6":
                    ok, message = self.result_manager.export_to_csv(
                        self.prize_manager.get_prizes()
                    )
                    print(message)
                elif choice == "0":
                    print("Goodbye!")
                    break
                else:
                    print("Invalid option.")
        except (KeyboardInterrupt, EOFError):
            print("\nExiting system.")

    def _print_main_menu(self) -> None:
        print("\n==== Main Menu ====")
        print("1. Team building list management")
        print("2. View department groups")
        print("3. Prize configuration")
        print("4. Start lottery")
        print("5. View results")
        print("6. Export results (txt/CSV)")
        print("0. Exit")

    # ------------------------------------------------------------ list module
    def _manage_list(self) -> None:
        print("\n-- List Management --")
        print("1. Load built-in default list")
        print("2. Upload custom txt list (each line: Name,Department Group)")
        print("0. Back")
        choice = self._ask("Select an option: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            if errors:
                self._report_errors(errors)
            if not users:
                print("No valid users loaded. Current list unchanged.")
                return
            self.users = users
            print(f"Loaded {len(users)} users from the default list.")
        elif choice == "2":
            path = self._ask("Enter the txt file path: ").strip('"')
            users, errors = self.list_manager.load_custom_list(path)
            if errors:
                self._report_errors(errors)
                print(f"{len(users)} valid user(s) detected.")
                while True:
                    decision = self._ask(
                        "Type 'r' to remove invalid data and keep valid users, "
                        "or 't' to terminate upload: "
                    ).lower()
                    if decision in ("r", "t"):
                        break
                    print("Please enter 'r' or 't'.")
                if decision == "t":
                    print("Upload terminated. Current list unchanged.")
                    return
            if not users:
                print("No valid users found. Current list unchanged.")
                return
            self.users = users
            print(f"Loaded {len(users)} users from '{path}'.")
        else:
            return

    def _report_errors(self, errors: list[str]) -> None:
        print(f"Detected {len(errors)} problem(s):")
        for message in errors:
            print(f"  - {message}")

    def _show_groups(self) -> None:
        if not self.users:
            print("No list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for group, count in info.items():
            print(f"  {group}: {count} person(s)")
        print(f"Total: {len(self.users)} person(s)")

    # ----------------------------------------------------------- prize module
    def _manage_prizes(self) -> None:
        while True:
            print("\n-- Prize Configuration --")
            print("1. View prizes")
            print("2. Load preset prizes")
            print("3. Add custom prize")
            print("4. Set avoid groups for a prize")
            print("5. Reorder lottery sequence")
            print("0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._view_prizes()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                for message in errors:
                    print(f"Error: {message}")
                if not errors:
                    print("Preset prizes loaded.")
            elif choice == "3":
                self._add_prize()
            elif choice == "4":
                self._set_avoid_groups()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for i, prize in enumerate(prizes, 1):
            groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"{i}. {prize.name} | Quantity: {prize.quantity} | "
                f"Lottery person: {drawer} | Avoid groups: {groups}"
            )

    def _add_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask_positive_int("Quantity: ")
        drawer = self._ask("Associated lottery person (Enter to skip): ") or None
        groups = self._select_groups()
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._view_prizes()
        index = self._ask_index("Select prize number (0 to cancel): ", len(prizes))
        if index is None:
            return
        groups = self._select_groups()
        self.prize_manager.set_avoid_groups(index, groups)
        print("Avoid groups updated.")

    def _reorder_prizes(self) -> None:
        if not self.prize_manager.get_prizes():
            print("No prizes configured.")
            return
        self._view_prizes()
        raw = self._ask("Enter new order as serial numbers, comma-separated (e.g. 2,1,3): ")
        try:
            order = [int(token) for token in raw.split(",") if token.strip()]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid order: each serial number must appear exactly once.")

    # -------------------------------------------------------- lottery process
    def _run_lottery(self) -> None:
        if not self.users:
            print("Please load a team building list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure at least one prize first.")
            return
        if self.result_manager.get_all_winners():
            answer = self._ask("Results already exist. Clear them and start over? (y/n): ")
            if answer.lower() != "y":
                return
            self.result_manager = ResultManager()

        lottery = LotteryManager(self.users)
        print("\n=== Lottery started ===")
        print("Commands: Enter = draw next winner | 'pause' = pause | 'terminate' = end current round")
        for position, prize in enumerate(prizes, 1):
            self._run_round(lottery, prize, position, len(prizes))
        print("\n=== All rounds completed ===")
        self._show_results()

    def _run_round(self, lottery: LotteryManager, prize: Prize, position: int, total: int) -> None:
        print(f"\n--- Round {position}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print("Rules:")
        for rule in self._describe_rules(lottery, prize):
            print(f"  - {rule}")

        round_winners: list[User] = []
        while len(round_winners) < prize.quantity:
            print(f"Currently drawing the {ordinal(len(round_winners) + 1)} winner...")
            command = self._ask("Press Enter to draw (pause / terminate): ").lower()
            if command == "pause":
                if not self._wait_while_paused():
                    print("Round terminated by operator.")
                    break
            elif command == "terminate":
                print("Round terminated by operator.")
                break
            elif command not in ("", "continue"):
                print("Unknown command.")
                continue

            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize. Round ends.")
                break
            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")

        print(f"\nRound {position} results ({prize.name}):")
        if round_winners:
            for i, winner in enumerate(round_winners, 1):
                print(f"  {i}. {winner.name} ({winner.department})")
        else:
            print("  No winners in this round.")

    def _wait_while_paused(self) -> bool:
        """Block while paused. Returns True to resume, False to terminate the round."""
        print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
        while True:
            command = self._ask("(paused) > ").lower()
            if command == "continue":
                print("Lottery resumed.")
                return True
            if command == "terminate":
                return False
            print("Unknown command. Type 'continue' or 'terminate'.")

    def _describe_rules(self, lottery: LotteryManager, prize: Prize) -> list[str]:
        rules = ["Previous winners are excluded."]
        drawer = prize.associated_drawer
        if drawer:
            rules.append(f"Lottery person: {drawer}")
        if drawer == LI_BIN:
            rules.append("Only previous winners are filtered; avoidance groups are not applied.")
        elif prize.avoid_groups:
            rules.append("Avoided groups: " + ", ".join(prize.avoid_groups))
        else:
            rules.append("No avoidance groups.")
        if drawer == MA_JIAQI:
            rules.append(
                f"{CHENG_RU_GROUP} protection: if neither of the last two draws by "
                f"Chen Qixian / Jin Duo included a {CHENG_RU_GROUP} member, only "
                f"{CHENG_RU_GROUP} members are eligible (overrides avoidance groups)."
            )
        rules.append(f"Eligible candidates now: {lottery.eligible_count(prize)}")
        return rules

    # ---------------------------------------------------------------- results
    def _show_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        if not any(grouped.values()):
            print("No winners yet.")
            return
        print("\n=== Winner List ===")
        print(f"{'Name':<15}{'Department':<25}Prize")
        for prize in prizes:
            for winner in grouped.get(prize.name, []):
                print(
                    f"{winner.user.name:<15}{winner.user.department:<25}{winner.prize.name}"
                )


def main() -> None:
    LotteryCLI().run()
