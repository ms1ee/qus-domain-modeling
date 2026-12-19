"""Interactive command-line interface controlling the whole lottery process."""

from __future__ import annotations

from lottery_system.models import is_cheng_ru_group, normalize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import (
    CHEN_QIXIAN,
    JIN_DUO,
    LI_BIN,
    MA_JIAQI,
    LotteryManager,
)
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager

DRAWER_CHOICES = [CHEN_QIXIAN, JIN_DUO, MA_JIAQI, LI_BIN]

BANNER = """
==============================================
   Company Team Building Smart Lottery System
==============================================
"""


def ordinal(n: int) -> str:
    """Return the English ordinal for n (1 -> 1st)."""
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Drives participant setup, prize configuration, lottery rounds and results."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []
        self.lottery_manager: LotteryManager | None = None

    @staticmethod
    def _ask(prompt: str = "") -> str:
        return input(prompt).strip()

    # ------------------------------------------------------------------ flow

    def run(self) -> None:
        try:
            print(BANNER)
            if not self._setup_participants():
                print("Program ended without running a lottery.")
                return
            if not self._setup_prizes():
                print("Program ended without running a lottery.")
                return
            self._run_lottery()
            self._show_summary()
            self._offer_export()
            print("\nThank you for using the lottery system.")
        except (EOFError, KeyboardInterrupt):
            print("\nProgram interrupted. Exiting.")

    # ------------------------------------------------------ participant setup

    def _setup_participants(self) -> bool:
        print("\n=== Step 1: Participant List ===")
        print("1. Load built-in default team building list")
        print("2. Upload custom txt list (format: Name,Department Group per line)")
        print("0. Exit")
        while True:
            choice = self._ask("Select an option: ")
            if choice == "0":
                return False
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter txt file path: ")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                print("Invalid option.")
                continue

            if errors:
                print(f"\n{len(errors)} problem(s) found in the list:")
                for error in errors:
                    print(f"  {error}")
                if not users:
                    print("No valid participants could be loaded. Please check the file.")
                    continue
                action = self._ask(
                    "Type 'remove' to drop invalid lines and continue, "
                    "or 'terminate' to abort this upload: "
                ).lower()
                if action != "remove":
                    print("Upload terminated.")
                    continue

            valid, duplicates = self.list_manager.validate_users(users)
            if duplicates:
                print(f"\n{len(duplicates)} duplicate name(s) detected:")
                for dup in duplicates:
                    print(f"  {dup.name} ({dup.department})")
                action = self._ask(
                    "Type 'remove' to keep only the first occurrence of each name, "
                    "or 'terminate' to abort this upload: "
                ).lower()
                if action != "remove":
                    print("Upload terminated.")
                    continue

            if not valid:
                print("No valid participants remain.")
                continue

            self.users = valid
            break

        self.lottery_manager = LotteryManager(self.users)
        self._show_group_info()
        return True

    def _show_group_info(self) -> None:
        info = self.list_manager.get_group_info(self.users)
        print(f"\nValid participants: {len(self.users)}")
        print("Department groups:")
        for dept, count in info.items():
            marker = " [Cheng Ru Group]" if is_cheng_ru_group(dept) else ""
            print(f"  - {dept}: {count}{marker}")

    # ----------------------------------------------------------- prize setup

    def _setup_prizes(self) -> bool:
        print("\n=== Step 2: Prize Configuration ===")
        while True:
            print("\n1. Load preset prize library")
            print("2. Add custom prize")
            print("3. View prizes")
            print("4. Set avoidance groups for a prize")
            print("5. Reorder lottery sequence")
            print("6. Start lottery")
            print("0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "1":
                for message in self.prize_manager.load_default_prizes():
                    print(f"Note: {message}")
                print("Preset prize library loaded.")
            elif choice == "2":
                self._add_custom_prize()
            elif choice == "3":
                self._view_prizes()
            elif choice == "4":
                self._set_avoid_groups()
            elif choice == "5":
                self._reorder_prizes()
            elif choice == "6":
                if not self.prize_manager.get_prizes():
                    print("Please add at least one prize before starting the lottery.")
                    continue
                return True
            elif choice == "0":
                return False
            else:
                print("Invalid option.")

    def _choose_drawer(self) -> str | None:
        print("Associated lottery person:")
        for i, name in enumerate(DRAWER_CHOICES, 1):
            print(f"  {i}. {name}")
        raw = self._ask("Choose a number or enter a name (Enter for none): ")
        if not raw:
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(DRAWER_CHOICES):
            return DRAWER_CHOICES[int(raw) - 1]
        return raw

    def _choose_groups(self) -> list[str]:
        depts = list(self.list_manager.get_group_info(self.users).keys())
        if not depts:
            return []
        print("Available department groups:")
        for i, dept in enumerate(depts, 1):
            print(f"  {i}. {dept}")
        raw = self._ask("Avoidance groups (numbers or names, comma-separated; Enter for none): ")
        if not raw:
            return []
        chosen: list[str] = []
        for token in [t.strip() for t in raw.split(",") if t.strip()]:
            if token.isdigit() and 1 <= int(token) <= len(depts):
                name = depts[int(token) - 1]
            else:
                matches = [d for d in depts if normalize(d) == normalize(token)]
                if not matches:
                    print(f"Warning: unknown group '{token}' ignored.")
                    continue
                name = matches[0]
            if name not in chosen:
                chosen.append(name)
        return chosen

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        drawer = self._choose_drawer()
        groups = self._choose_groups()
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize added: {prize.name} (quantity {prize.quantity}).")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _view_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for idx, prize in enumerate(prizes, 1):
            print(f"\n{idx}. {prize.name}")
            print(f"   Quantity: {prize.quantity}")
            print(f"   Associated person: {prize.associated_drawer or 'None'}")
            print(f"   Avoidance groups: {', '.join(prize.avoid_groups) or 'None'}")
            if self.lottery_manager is not None:
                print(f"   Rule: {self.lottery_manager.describe_rule(prize)}")

    def _set_avoid_groups(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for idx, prize in enumerate(prizes, 1):
            print(f"{idx}. {prize.name}")
        raw = self._ask("Select prize number: ")
        if not raw.isdigit() or not 1 <= int(raw) <= len(prizes):
            print("Invalid prize number.")
            return
        groups = self._choose_groups()
        if self.prize_manager.set_avoid_groups(int(raw) - 1, groups):
            print("Avoidance groups updated.")
        else:
            print("Failed to update avoidance groups.")

    def _reorder_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        for idx, prize in enumerate(prizes, 1):
            print(f"{idx}. {prize.name}")
        raw = self._ask("Enter new order as serial numbers separated by spaces (e.g. 3 1 2): ")
        try:
            order = [int(x) for x in raw.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid order: every serial number must appear exactly once.")

    # ------------------------------------------------------------ lottery run

    def _run_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        total_rounds = len(prizes)
        print(f"\n=== Step 3: Lottery Started ({total_rounds} round(s)) ===")
        for seq, prize in enumerate(prizes, 1):
            print(f"\n--- Round {seq}/{total_rounds}: {prize.name} ---")
            print(f"Quantity: {prize.quantity}")
            print(f"Rule: {self.lottery_manager.describe_rule(prize)}")

            winners = self._run_round(prize)
            self.lottery_manager.record_round_result(prize, [w.user for w in winners])

            print(f"\nRound {seq} results (winning order):")
            if winners:
                for i, winner in enumerate(winners, 1):
                    print(f"  {i}. {winner.user.name} ({winner.user.department})")
            else:
                print("  (no winners in this round)")

            if seq < total_rounds:
                self._ask("Press Enter to start the next round...")

    def _run_round(self, prize) -> list:
        winners = []
        for i in range(1, prize.quantity + 1):
            if not self.lottery_manager.has_candidates(prize):
                print("No eligible candidates remain. This round ends early.")
                break
            command = self._prompt_draw(i, prize.quantity)
            if command == "terminate":
                print("Round terminated by operator. Skipping remaining draws.")
                break
            print(f"Currently drawing the {ordinal(i)} winner...")
            user = self.lottery_manager.draw_one(prize)
            if user is None:
                print("No eligible candidates remain. This round ends early.")
                break
            winner = self.result_manager.add_winner(user, prize)
            winners.append(winner)
            print(f"Congratulations {user.name} ({user.department}) for winning {prize.name}!")
        return winners

    def _prompt_draw(self, index: int, total: int) -> str:
        """Returns 'draw' or 'terminate'. Handles pause/continue control."""
        while True:
            command = self._ask(
                f"[Winner {index}/{total}] Press Enter to draw, or type 'pause' / 'terminate': "
            ).lower()
            if command in ("", "draw", "continue"):
                return "draw"
            if command == "terminate":
                return "terminate"
            if command == "pause":
                print("Lottery PAUSED. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    control = self._ask("(paused) > ").lower()
                    if control == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if control == "terminate":
                        return "terminate"
                    print("Type 'continue' to resume or 'terminate' to end this round.")
            print("Unknown command. Use Enter, 'pause' or 'terminate'.")

    # ---------------------------------------------------------------- results

    def _show_summary(self) -> None:
        prizes = sorted(self.prize_manager.get_prizes(), key=lambda p: p.level)
        grouped = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Final Winner List (by prize level, then winning order) ===")
        for prize in prizes:
            print(f"\n{prize.name} (quantity: {prize.quantity})")
            winners = grouped.get(prize.name, [])
            if not winners:
                print("  (no winners)")
            for i, winner in enumerate(winners, 1):
                print(f"  {i}. {winner.user.name} ({winner.user.department})")

    def _offer_export(self) -> None:
        choice = self._ask(
            "\nExport winner list to awards_result_YYYYMMDD.txt in the current directory? (y/n): "
        ).lower()
        if choice in ("y", "yes"):
            _, message = self.result_manager.export_to_csv(self.prize_manager.get_prizes())
            print(message)
