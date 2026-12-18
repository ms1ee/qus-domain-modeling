import re

from lottery_system.config import (
    CHENG_RU_GROUP,
    FALLBACK_TARGET_PERSON,
    RELAXED_PERSON,
)
from lottery_system.models import Prize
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


def describe_rules(prize: Prize) -> str:
    """Build the human-readable rule description for a prize round."""
    rules = ["excludes previous winners"]
    drawer = prize.associated_drawer
    if drawer == RELAXED_PERSON:
        rules.append("special rule for Li Bin: avoidance groups are not applied")
    elif prize.avoid_groups:
        rules.append("avoids groups: " + ", ".join(prize.avoid_groups))
    if drawer == FALLBACK_TARGET_PERSON:
        rules.append(
            f"{CHENG_RU_GROUP} protection: if triggered, limited to {CHENG_RU_GROUP} members"
        )
    lottery_person = drawer if drawer else "none"
    return f"lottery person: {lottery_person}; " + "; ".join(rules)


class LotterySystemCLI:
    """Command-line interface controlling the whole lottery process."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.lottery_manager: LotteryManager | None = None

    # ----- helpers -------------------------------------------------------

    def _ask(self, prompt: str = "") -> str:
        return input(prompt).strip()

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
                if value > 0:
                    return value
            except ValueError:
                pass
            print("Please enter a positive integer.")

    def _ask_groups(self) -> list[str]:
        if self.users:
            groups = sorted({u.department for u in self.users})
            print("Available groups: " + ", ".join(groups))
        raw = self._ask("Avoidance groups (comma-separated, blank for none): ")
        return [g.strip() for g in raw.split(",") if g.strip()]

    # ----- main loop -----------------------------------------------------

    def run(self) -> None:
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        handlers = {
            "1": self.menu_list,
            "2": self.show_groups,
            "3": self.menu_prizes,
            "4": self.start_lottery,
            "5": self.menu_results,
        }
        try:
            while True:
                print(
                    "\nMain Menu:\n"
                    "  1. Load participant list\n"
                    "  2. View department groups\n"
                    "  3. Prize configuration\n"
                    "  4. Start lottery\n"
                    "  5. View / export results\n"
                    "  0. Exit"
                )
                choice = self._ask("Select an option: ")
                if choice == "0":
                    print("Goodbye!")
                    break
                handler = handlers.get(choice)
                if handler is None:
                    print("Invalid option.")
                    continue
                handler()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting.")

    # ----- list management ----------------------------------------------

    def menu_list(self) -> None:
        print(
            "\nList Loading:\n"
            "  1. Use built-in default list\n"
            "  2. Upload custom txt list (one 'Name,Department' per line)\n"
            "  0. Back"
        )
        choice = self._ask("Select an option: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
            self._apply_loaded_list(users, errors)
        elif choice == "2":
            path = self._ask("Path to txt file: ").strip('"').strip("'")
            users, errors = self.list_manager.load_custom_list(path)
            self._apply_loaded_list(users, errors)
        elif choice == "0":
            return
        else:
            print("Invalid option.")

    def _apply_loaded_list(self, users, errors) -> None:
        if errors:
            print("Errors found in the list:")
            for err in errors:
                print("  " + err)

        valid_users, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print("Duplicate names detected (later entries):")
            for dup in duplicates:
                print(f"  {dup.name} ({dup.department})")

        if errors or duplicates:
            choice = self._ask(
                "Enter 'remove' to discard invalid/duplicate data and continue, "
                "or 'terminate' to abort the upload: "
            ).lower()
            if choice != "remove":
                print("Upload terminated. Current list unchanged.")
                return
            users = valid_users

        if not users:
            print("No valid users found. Current list unchanged.")
            return

        self.users = users
        self.lottery_manager = None
        print(f"List loaded successfully: {len(self.users)} people.")

    def show_groups(self) -> None:
        if not self.users:
            print("No list loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("Department groups:")
        for dept, count in sorted(info.items()):
            print(f"  {dept}: {count} people")
        print(f"Total: {len(self.users)} people")

    # ----- prize configuration ------------------------------------------

    def menu_prizes(self) -> None:
        while True:
            print(
                "\nPrize Configuration:\n"
                "  1. Load preset prizes\n"
                "  2. Add custom prize\n"
                "  3. Set avoidance groups for a prize\n"
                "  4. View prizes\n"
                "  5. Reorder lottery sequence\n"
                "  0. Back"
            )
            choice = self._ask("Select an option: ")
            if choice == "0":
                return
            if choice == "1":
                errors = self.prize_manager.load_default_prizes()
                for err in errors:
                    print(err)
                print("Preset prizes loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._set_avoid_groups()
            elif choice == "4":
                self._show_prizes()
            elif choice == "5":
                self._reorder_prizes()
            else:
                print("Invalid option.")

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("Lottery sequence:")
        for i, p in enumerate(prizes, start=1):
            print(
                f"  {i}. {p.name} | quantity: {p.quantity} | "
                f"lottery person: {p.associated_drawer or '-'} | "
                f"avoid groups: {', '.join(p.avoid_groups) or '-'}"
            )

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        if not name:
            print("Prize name cannot be empty.")
            return
        quantity = self._ask_positive_int("Quantity: ")
        groups = self._ask_groups()
        drawer = self._ask("Associated lottery person (blank for none): ") or None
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
        self._show_prizes()
        position = self._ask_positive_int("Prize serial number: ")
        groups = self._ask_groups()
        if self.prize_manager.update_avoid_groups(position, groups):
            print("Avoidance groups updated.")
        else:
            print("Invalid serial number.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        self._show_prizes()
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(x) for x in re.split(r"[\s,]+", raw) if x]
        except ValueError:
            print("Invalid input: please enter integers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
            self._show_prizes()
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ----- lottery process ----------------------------------------------

    def start_lottery(self) -> None:
        if not self.users:
            print("Please load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return
        if self.result_manager.all_winners():
            confirm = self._ask("Results already exist. Restart and clear them? (yes/no): ").lower()
            if confirm not in ("yes", "y"):
                return

        self.result_manager = ResultManager()
        self.lottery_manager = LotteryManager(self.users)
        print("\nLottery started. Commands: Enter = draw next, 'pause', 'terminate' (end this round).")

        total = len(prizes)
        for round_no, prize in enumerate(prizes, start=1):
            self._run_round(round_no, total, prize)

        print("\nAll rounds completed.")
        self._print_final_results()

    def _await_action(self, prompt: str) -> str:
        """Return 'draw' or 'terminate' according to the user's command."""
        while True:
            cmd = self._ask(prompt).lower()
            if cmd == "":
                return "draw"
            if cmd == "terminate":
                return "terminate"
            if cmd == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    sub = self._ask("> ").lower()
                    if sub == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if sub == "terminate":
                        return "terminate"
                    print("Unknown command. Use 'continue' or 'terminate'.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    def _run_round(self, round_no: int, total: int, prize: Prize) -> None:
        print(f"\n===== Round {round_no}/{total}: {prize.name} =====")
        print(f"Quantity: {prize.quantity}")
        print(f"Rules: {describe_rules(prize)}")
        if (
            prize.associated_drawer == FALLBACK_TARGET_PERSON
            and self.lottery_manager.is_fallback_active()
        ):
            print(
                f"[Fallback ACTIVE] {CHENG_RU_GROUP} protection: "
                f"candidates limited to {CHENG_RU_GROUP} members."
            )

        round_winners = []
        drawn = 0
        while drawn < prize.quantity:
            position = drawn + 1
            print(f"Currently drawing the {_ordinal(position)} winner...")
            action = self._await_action(
                "Press Enter to draw (or 'pause' / 'terminate'): "
            )
            if action == "terminate":
                skipped = prize.quantity - drawn
                print(f"Round terminated. {skipped} remaining slot(s) skipped.")
                break

            winner = self.lottery_manager.draw(prize)
            if winner is None:
                print("No eligible candidate remains for this prize. Round ends.")
                break

            self.result_manager.add_winner(winner, prize)
            round_winners.append(winner)
            drawn += 1
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}")

        print(f"\nRound {round_no} results ({len(round_winners)} winner(s)):")
        if not round_winners:
            print("  (none)")
        for idx, w in enumerate(round_winners, start=1):
            print(f"  {idx}. {w.name} - {w.department}")

    def _print_final_results(self) -> None:
        prizes = self.prize_manager.get_prizes()
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n===== Final Winner List (by prize level) =====")
        for prize_name, winners in grouped.items():
            print(f"{prize_name}:")
            if not winners:
                print("  (no winners)")
            for w in winners:
                print(f"  {w.order}. {w.user.name} - {w.user.department}")

    # ----- results ------------------------------------------------------

    def menu_results(self) -> None:
        print("\nResults:\n  1. View winner list\n  2. Export to txt\n  0. Back")
        choice = self._ask("Select an option: ")
        if choice == "1":
            self._print_final_results()
        elif choice == "2":
            success, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
            print(message)
        elif choice == "0":
            return
        else:
            print("Invalid option.")


def main() -> None:
    LotterySystemCLI().run()


if __name__ == "__main__":
    main()
