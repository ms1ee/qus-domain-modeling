"""Command-line interface for the lottery process."""

from __future__ import annotations

from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

PAUSE_CMD = "pause"
CONTINUE_CMD = "continue"
TERMINATE_CMD = "terminate"


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive controller for list setup, prize configuration and lottery."""

    def __init__(self):
        self._lists = ListManager()
        self._prizes = PrizeManager()
        self._users = []
        self._results: ResultManager | None = None
        self._lottery_done = False

    # ----- helpers -------------------------------------------------------
    @staticmethod
    def _ask(prompt: str) -> str:
        return input(prompt)

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt).strip()
            try:
                value = int(raw)
            except ValueError:
                print("Please enter a whole number.")
                continue
            if value > 0:
                return value
            print("Quantity must be a positive number.")

    @staticmethod
    def _parse_groups(raw: str) -> list[str]:
        return [part.strip() for part in raw.split(",") if part.strip()]

    def _group_names(self) -> list[str]:
        return list(self._lists.get_group_info(self._users).keys())

    # ----- entry ---------------------------------------------------------
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        try:
            if not self._setup_list_stage():
                print("Exiting.")
                return
            self._main_menu()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")

    # ----- list stage ----------------------------------------------------
    def _setup_list_stage(self) -> bool:
        while True:
            print("\n--- Participant List ---")
            print("1. Load built-in default team building list")
            print("2. Upload custom txt list (format: Name,Department per line)")
            print("0. Exit")
            choice = self._ask("Select: ").strip()
            if choice == "1":
                users, errors = self._lists.load_default_list()
            elif choice == "2":
                path = self._ask("Enter txt file path: ").strip().strip('"')
                users, errors = self._lists.load_custom_list(path)
            elif choice == "0":
                return False
            else:
                print("Invalid choice.")
                continue

            valid = self._verify_list(users, errors)
            if valid is not None:
                self._users = valid
                print(f"\nParticipant list ready: {len(valid)} participants.")
                return True

    def _verify_list(self, users, errors):
        valid, duplicates = self._lists.validate_users(users)
        if not errors and not duplicates:
            print(f"List verified: {len(valid)} valid entries, no issues found.")
            return valid

        print("\nVerification issues detected:")
        for error in errors:
            print(f"  - {error}")
        for dup in duplicates:
            print(f"  - Duplicate name removed: {dup.name} ({dup.department})")

        while True:
            print("\nOptions:")
            print("  [c] Continue with valid entries (format errors and duplicates removed)")
            print("  [r] Manually remove additional names")
            print("  [t] Terminate upload")
            option = self._ask("Choice: ").strip().lower()
            if option == "c":
                if not valid:
                    print("No valid entries remain; choose another option.")
                    continue
                return valid
            if option == "r":
                valid = self._remove_names(valid)
            elif option == "t":
                print("Upload terminated.")
                return None
            else:
                print("Invalid option.")

    def _remove_names(self, valid):
        raw = self._ask("Enter names to remove (comma separated): ")
        targets = {name.strip().casefold() for name in raw.split(",") if name.strip()}
        remaining = [u for u in valid if u.name.strip().casefold() not in targets]
        print(f"Removed {len(valid) - len(remaining)} entries.")
        return remaining

    # ----- main menu -----------------------------------------------------
    def _main_menu(self) -> None:
        while True:
            print("\n=== Main Menu ===")
            print("1. View department groups")
            print("2. Prize configuration")
            print("3. Start lottery")
            print("4. Show results")
            print("5. Export results to txt")
            print("0. Exit")
            choice = self._ask("Select: ").strip()
            if choice == "1":
                self._show_groups()
            elif choice == "2":
                self._prize_menu()
            elif choice == "3":
                self._start_lottery()
            elif choice == "4":
                self._show_results()
            elif choice == "5":
                self._export_results()
            elif choice == "0":
                print("Goodbye.")
                return
            else:
                print("Invalid choice.")

    def _show_groups(self) -> None:
        info = self._lists.get_group_info(self._users)
        print("\n--- Department Groups ---")
        if not info:
            print("No groups available.")
            return
        for group, count in info.items():
            print(f"  {group}: {count} people")
        print(f"  Total: {len(self._users)} people")

    # ----- prize configuration ------------------------------------------
    def _prize_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. List prizes (draw sequence)")
            print("2. Load preset prize library")
            print("3. Add custom prize")
            print("4. Set avoidance groups for a prize")
            print("5. Reorder prizes (draw sequence)")
            print("0. Back")
            choice = self._ask("Select: ").strip()
            if choice == "1":
                self._print_prizes()
            elif choice == "2":
                errors = self._prizes.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prize library loaded.")
            elif choice == "3":
                self._add_custom_prize()
            elif choice == "4":
                self._set_prize_avoid_groups()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid choice.")

    def _print_prizes(self) -> None:
        prizes = self._prizes.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for index, prize in enumerate(prizes, start=1):
            drawer = prize.associated_drawer or "-"
            groups = ", ".join(prize.avoid_groups) or "-"
            print(
                f"  {index}. {prize.name} | quantity: {prize.quantity} | "
                f"lottery person: {drawer} | avoid groups: {groups}"
            )

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        quantity = self._ask_positive_int("Quantity: ")
        drawer = self._ask("Associated lottery person (blank for none): ").strip() or None
        groups = self._parse_groups(
            self._ask("Avoidance groups, comma separated (blank for none): ")
        )
        known = set(self._group_names())
        for group in groups:
            if group not in known:
                print(f"  Note: group '{group}' is not in the current participant list.")
        try:
            self._prizes.add_prize(name, quantity, groups, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _set_prize_avoid_groups(self) -> None:
        prizes = self._prizes.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes()
        raw = self._ask("Prize number: ").strip()
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize number.")
            return
        print("Available groups: " + ", ".join(self._group_names()))
        groups = self._parse_groups(
            self._ask("Avoidance groups, comma separated (blank to clear): ")
        )
        if self._prizes.set_avoid_groups(int(raw) - 1, groups):
            print("Avoidance groups updated.")
        else:
            print("Failed to update avoidance groups.")

    def _reorder_prizes(self) -> None:
        prizes = self._prizes.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._print_prizes()
        print("Enter the current serial numbers in the desired draw order, separated by spaces.")
        raw = self._ask("New order: ").split()
        try:
            order = [int(x) for x in raw]
        except ValueError:
            print("Invalid input: please enter serial numbers only.")
            return
        if self._prizes.reorder_prizes(order):
            print("Draw sequence updated.")
            self._print_prizes()
        else:
            print(f"Invalid order: must be a permutation of 1..{len(prizes)}.")

    # ----- lottery process ----------------------------------------------
    def _start_lottery(self) -> None:
        if self._lottery_done:
            print("The lottery has already been completed in this session.")
            return
        prizes = self._prizes.get_prizes()
        if not prizes:
            print("No prizes configured. Please configure prizes first.")
            return
        if not self._users:
            print("No participants loaded.")
            return

        print("\n=== Lottery Start ===")
        print("Commands: [Enter] draw next | 'pause' interrupt | 'terminate' end this round")
        lottery = LotteryManager(self._users)
        results = ResultManager()
        total = len(prizes)
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, total, prize, lottery, results)

        self._results = results
        self._lottery_done = True
        print("\nAll lottery rounds completed.")
        self._show_results()

    def _run_round(self, round_no, total, prize, lottery, results) -> None:
        print(f"\n--- Round {round_no}/{total}: {prize.name} ---")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {lottery.describe_rule(prize)}")

        round_winners = []
        terminated = False
        draw_index = 1
        while draw_index <= prize.quantity and not terminated:
            if not lottery.has_eligible(prize):
                print("No eligible candidates remain for this prize; round ends.")
                break

            cmd = self._ask(
                f"Currently drawing the {_ordinal(draw_index)} winner "
                f"[Enter=draw / pause / terminate]: "
            ).strip().lower()

            if cmd == PAUSE_CMD:
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    cmd = self._ask("(paused) > ").strip().lower()
                    if cmd == CONTINUE_CMD:
                        print("Lottery resumed.")
                        break
                    if cmd == TERMINATE_CMD:
                        terminated = True
                        break
                    print("While paused, only 'continue' or 'terminate' is accepted.")
                continue

            if cmd == TERMINATE_CMD:
                terminated = True
                print("Current round terminated; skipping remaining draws.")
                continue

            if cmd == CONTINUE_CMD:
                print("Lottery is already running.")
                continue

            if cmd != "":
                print("Unknown command.")
                continue

            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible candidates remain for this prize; round ends.")
                break
            results.add_winner(winner, prize)
            round_winners.append(winner)
            print(
                f"Congratulations {winner.name} ({winner.department}) "
                f"for winning {prize.name}!"
            )
            draw_index += 1

        lottery.finish_round(prize, round_winners)

        print(f"\nRound {round_no} results (winning order):")
        if not round_winners:
            print("  No winners in this round.")
        for order, winner in enumerate(round_winners, start=1):
            print(f"  {order}. {winner.name} ({winner.department})")

    # ----- results -------------------------------------------------------
    def _show_results(self) -> None:
        if self._results is None:
            print("No results yet.")
            return
        prizes = self._prizes.get_prizes()
        grouped = self._results.get_winners_by_prize(prizes)
        print("\n=== Winner List ===")
        ordered = sorted(prizes, key=lambda p: p.level)
        for prize in ordered:
            print(f"\n{prize.name}")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for index, winner in enumerate(winners, start=1):
                print(f"  {index}. {winner.user.name} ({winner.user.department})")

    def _export_results(self) -> None:
        if self._results is None or not self._results.get_all_winners():
            print("No results to export.")
            return
        success, message = self._results.export_to_csv(self._prizes.get_prizes())
        print(message if success else f"Error: {message}")


def main() -> None:
    LotteryCLI().run()


if __name__ == "__main__":
    main()
