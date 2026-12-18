"""Command-line interface for the lottery system."""

from __future__ import annotations

from lottery_system.models import User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager, describe_rule
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

MENU = """
========== Main Menu ==========
 1. Load default team building list
 2. Upload custom txt list
 3. View department groups
 4. Load default prize library
 5. Add custom prize
 6. View prizes
 7. Reorder prize sequence
 8. Start lottery
 9. Show winner list
10. Export winner list to txt
 0. Exit
"""


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryApp:
    """Interactive, menu-driven lottery application."""

    def __init__(self) -> None:
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users: list[User] = []
        self.lottery_manager: LotteryManager | None = None
        self.lottery_done = False

    # ------------------------------------------------------------------ helpers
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
            if value >= 1:
                return value
            print("The value must be at least 1.")

    # --------------------------------------------------------------- main loop
    def run(self) -> int:
        print("=== Company Team Building Smart Lottery System ===")
        while True:
            print(MENU)
            choice = self._ask("Select an option: ").strip()
            if choice == "0":
                print("Goodbye!")
                return 0
            elif choice == "1":
                users, errors = self.list_manager.load_default_list()
                self._accept_users(users, errors)
            elif choice == "2":
                self._upload_custom_list()
            elif choice == "3":
                self._show_groups()
            elif choice == "4":
                errors = self.prize_manager.load_default_prizes()
                for error in errors:
                    print(f"  - {error}")
                print("Default prize library loaded.")
            elif choice == "5":
                self._add_prize()
            elif choice == "6":
                self._show_prizes()
            elif choice == "7":
                self._reorder_prizes()
            elif choice == "8":
                self._start_lottery()
            elif choice == "9":
                self._show_winners()
            elif choice == "10":
                self._export()
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------ list module
    def _upload_custom_list(self) -> None:
        path = self._ask("Enter the path of the txt list file: ").strip().strip('"')
        if not path:
            print("No path entered.")
            return
        users, errors = self.list_manager.load_custom_list(path)
        self._accept_users(users, errors)

    def _accept_users(self, users: list[User], errors: list[str]) -> None:
        valid, duplicates = self.list_manager.validate_users(users)
        problems = list(errors) + [
            f"Duplicate Name: '{u.name},{u.department}' is already listed"
            for u in duplicates
        ]

        if problems:
            print("Problems found in the list:")
            for problem in problems:
                print(f"  - {problem}")
            valid = self._resolve_problems(valid)
            if valid is None:
                print("Upload terminated. Current list unchanged.")
                return

        if not valid:
            print("No valid participants. The list was not loaded.")
            return

        self.users = valid
        self.result_manager = ResultManager()
        self.lottery_manager = None
        self.lottery_done = False
        print(f"Loaded {len(valid)} valid participant(s).")

    def _resolve_problems(self, valid: list[User]) -> list[User] | None:
        while True:
            print(
                "Options: [r] remove invalid data and continue with valid entries  "
                "[m] manually remove valid entries by name  [t] terminate upload"
            )
            choice = self._ask("Your choice: ").strip().lower()
            if choice == "r":
                return valid
            if choice == "t":
                return None
            if choice == "m":
                raw = self._ask("Enter names to remove (comma separated): ")
                names = {n.strip() for n in raw.split(",") if n.strip()}
                before = len(valid)
                valid = [u for u in valid if u.name not in names]
                print(f"Removed {before - len(valid)} entr(y/ies).")
            else:
                print("Invalid option.")

    def _show_groups(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for dept, count in sorted(info.items()):
            print(f"  {dept}: {count} people")
        print(f"Total: {len(self.users)} people")

    # ----------------------------------------------------------- prize module
    def _add_prize(self) -> None:
        name = self._ask("Prize name: ").strip()
        quantity = self._ask_positive_int("Quantity: ")
        if self.users:
            known = sorted(self.list_manager.get_group_info(self.users))
            print("Known groups: " + ", ".join(known))
        raw_groups = self._ask("Avoidance groups (comma separated, empty for none): ")
        avoid = [g.strip() for g in raw_groups.split(",") if g.strip()]
        drawer = self._ask("Associated lottery person (empty for none): ").strip() or None
        try:
            self.prize_manager.add_prize(name, quantity, avoid, drawer)
            print("Prize added.")
        except ValueError as exc:
            print(f"Could not add prize: {exc}")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for seq, prize in enumerate(prizes, start=1):
            print(f"{seq}. {prize.name} | quantity: {prize.quantity}")
            print(f"   Rule: {describe_rule(prize)}")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces: ")
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize sequence updated.")
        else:
            print(f"Invalid order. Use each number 1-{len(prizes)} exactly once.")

    # ------------------------------------------------------- lottery process
    def _start_lottery(self) -> None:
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.lottery_done:
            print("Lottery already completed. Load the list again to restart.")
            return

        self.lottery_manager = LotteryManager(self.users)
        print("\n=== Lottery starts ===")
        for seq, prize in enumerate(prizes, start=1):
            print(f"\n--- Round {seq}: {prize.name} | Quantity: {prize.quantity} ---")
            print(f"Rule: {describe_rule(prize)}")
            eligible = self.lottery_manager.get_eligible_count(prize)
            if eligible < prize.quantity:
                print(
                    f"Warning: only {eligible} eligible candidate(s) remain; "
                    f"this round will draw at most {eligible}."
                )
            self._run_round(prize)

        self.lottery_done = True
        print("\n=== All rounds completed ===")
        self._show_winners()
        answer = self._ask("Export the winner list to a txt file now? (y/n): ")
        if answer.strip().lower() == "y":
            self._export()

    def _run_round(self, prize) -> None:
        lm = self.lottery_manager
        if lm is None:
            return
        lm.start_round()
        drawn: list[User] = []
        terminated = False

        while len(drawn) < prize.quantity and not terminated:
            cmd = self._ask(
                "[Enter] draw next | 'pause' | 'terminate' > "
            ).strip().lower()

            if cmd == "terminate":
                print("Current round terminated; remaining winners are skipped.")
                break

            if cmd == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    sub = self._ask("paused > ").strip().lower()
                    if sub == "continue":
                        print("Lottery resumed.")
                        break
                    if sub == "terminate":
                        print("Current round terminated; remaining winners are skipped.")
                        terminated = True
                        break
                    print("Lottery is paused. Type 'continue' or 'terminate'.")
                continue

            if cmd == "continue":
                print("Lottery is not paused.")
                continue

            if cmd != "":
                print("Unknown command.")
                continue

            position = len(drawn) + 1
            print(f"Currently drawing the {_ordinal(position)} winner...")
            user = lm.draw_one(prize)
            if user is None:
                print("No eligible candidates remain for this prize; round ends.")
                break
            self.result_manager.add_winner(user, prize)
            drawn.append(user)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}")

        lm.finish_round(prize)
        print(f"\nResults of {prize.name}:")
        if not drawn:
            print("  (no winners)")
        for idx, user in enumerate(drawn, start=1):
            print(f"  {idx}. {user.name} ({user.department})")

    # ---------------------------------------------------------- results module
    def _show_winners(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n========== Winner List ==========")
        for prize in prizes:
            print(f"\n{prize.name} (quantity: {prize.quantity}):")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.order}. {winner.user.name} - "
                    f"{winner.user.department} - {prize.name}"
                )

    def _export(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not self.result_manager.get_all_winners():
            print("No winners to export yet.")
            return
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main() -> int:
    app = LotteryApp()
    try:
        return app.run()
    except (EOFError, KeyboardInterrupt):
        print("\nExiting.")
        return 0
