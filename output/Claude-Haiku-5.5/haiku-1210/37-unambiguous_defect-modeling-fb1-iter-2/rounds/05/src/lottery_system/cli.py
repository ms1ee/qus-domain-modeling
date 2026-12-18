"""Command-line interface for the team building lottery system."""

from lottery_system.models import normalize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager
from lottery_system.services.result_manager import ResultManager, sort_prizes_by_level


def _ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Interactive menu-driven controller."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.result_manager = ResultManager()
        self.users = []

    @staticmethod
    def _ask(prompt=""):
        return input(prompt).strip()

    def run(self):
        print("=" * 60)
        print("Company Team Building Smart Lottery System")
        print("=" * 60)
        while True:
            print("\nMain Menu")
            print("1. Load participant list")
            print("2. View department groups")
            print("3. Configure prizes")
            print("4. Start lottery")
            print("5. Show winner summary")
            print("6. Export winner list to txt")
            print("0. Exit")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._load_participants()
            elif choice == "2":
                self._show_groups()
            elif choice == "3":
                self._prize_menu()
            elif choice == "4":
                self._run_lottery()
            elif choice == "5":
                self._show_summary()
            elif choice == "6":
                self._export()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ----- participant list -------------------------------------------------

    def _resolve_issue(self, prompt):
        """Ask whether to remove invalid data ('remove') or abort ('terminate')."""
        while True:
            answer = self._ask(prompt).lower()
            if answer == "remove":
                return True
            if answer == "terminate":
                return False
            print("Please type 'remove' or 'terminate'.")

    def _load_participants(self):
        print("\nParticipant list source:")
        print("1. Built-in default team building list")
        print("2. Custom txt file (one 'Name,Department' per line)")
        choice = self._ask("Select an option: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = self._ask("Enter txt file path: ")
            if not path:
                print("No path given. Upload cancelled.")
                return
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Cancelled.")
            return

        if errors:
            print(f"\n{len(errors)} format error(s) found:")
            for error in errors:
                print(f"  - {error}")
            if not self._resolve_issue(
                "Type 'remove' to drop invalid lines and continue, "
                "or 'terminate' to abort the upload: "
            ):
                print("Upload terminated.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"\n{len(duplicates)} duplicate name(s) found:")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")
            if not self._resolve_issue(
                "Type 'remove' to keep the first occurrence of each name and continue, "
                "or 'terminate' to abort the upload: "
            ):
                print("Upload terminated.")
                return

        if not valid:
            print("No valid participants loaded.")
            return

        self.users = valid
        print(f"\nLoaded {len(valid)} participant(s).")
        self._show_groups()

    def _show_groups(self):
        if not self.users:
            print("No participants loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for department, count in sorted(info.items()):
            print(f"  {department}: {count} people")

    # ----- prizes -----------------------------------------------------------

    def _prize_menu(self):
        while True:
            prizes = self.prize_manager.get_prizes()
            print("\nPrize configuration (lottery order):")
            if not prizes:
                print("  (no prizes configured)")
            for idx, prize in enumerate(prizes, 1):
                print(
                    f"  {idx}. {prize.name} | quantity: {prize.quantity} | "
                    f"drawer: {prize.associated_drawer or '-'} | "
                    f"avoid groups: {', '.join(prize.avoid_groups) or '-'}"
                )
            print("1. Add custom prize")
            print("2. Load preset prizes")
            print("3. Change prize order")
            print("0. Back")
            choice = self._ask("Select an option: ")
            if choice == "1":
                self._add_prize()
            elif choice == "2":
                errors = self.prize_manager.load_default_prizes()
                if errors:
                    for error in errors:
                        print(f"  - {error}")
                else:
                    print("Preset prizes loaded.")
            elif choice == "3":
                self._reorder_prizes()
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_prize(self):
        name = self._ask("Prize name: ")
        quantity_text = self._ask("Quantity: ")
        try:
            quantity = int(quantity_text)
        except ValueError:
            print("Quantity must be an integer.")
            return
        if self.users:
            groups = sorted(self.list_manager.get_group_info(self.users).keys())
            print("Available groups: " + ", ".join(groups))
        avoid_text = self._ask("Avoid groups (comma-separated, optional): ")
        drawer = self._ask("Associated lottery person (optional): ")
        try:
            prize = self.prize_manager.add_prize(
                name, quantity, avoid_text.split(","), drawer or None
            )
            print(f"Prize added: {prize.name}")
        except ValueError as exc:
            print(f"Failed to add prize: {exc}")

    def _reorder_prizes(self):
        if not self.prize_manager.get_prizes():
            print("No prizes to reorder.")
            return
        text = self._ask("Enter new order as serial numbers separated by spaces (e.g. 2 1 3): ")
        try:
            order = [int(value) for value in text.split()]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
        else:
            print("Invalid order. Use each current serial number exactly once.")

    # ----- lottery ----------------------------------------------------------

    def _run_lottery(self):
        if not self.users:
            print("Please load a participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Please configure prizes first.")
            return

        self.result_manager = ResultManager()
        lottery = LotteryManager(self.users)
        print("\nLottery starts!")
        for idx, prize in enumerate(prizes, 1):
            print(f"\n--- Round {idx}/{len(prizes)} ---")
            self._run_round(lottery, prize)
        print("\nAll rounds completed.")
        self._show_summary()

    def _describe_rules(self, lottery, prize):
        rules = ["Previous winners are excluded."]
        drawer = prize.associated_drawer
        if drawer is not None and normalize(drawer) == normalize("Li Bin"):
            rules.append("Special rule: Li Bin - relaxed filtering (avoid groups not applied).")
        elif prize.avoid_groups:
            rules.append("Avoid groups: " + ", ".join(prize.avoid_groups) + ".")
        if drawer is not None and normalize(drawer) == normalize("Ma Jiaqi"):
            if lottery.cheng_ru_protection_active(prize):
                rules.append("Cheng Ru group protection ACTIVE: only Cheng Ru Group members may win.")
            else:
                rules.append("Cheng Ru group protection inactive.")
        return " ".join(rules)

    def _run_round(self, lottery, prize):
        drawer = prize.associated_drawer or "None"
        print(f"Prize: {prize.name}")
        print(f"Quantity: {prize.quantity} | Lottery person: {drawer}")
        print(f"Rule: {self._describe_rules(lottery, prize)}")
        print("Commands: Enter = draw next, 'pause' = pause, 'terminate' = end this round")

        drawn = 0
        while drawn < prize.quantity:
            command = self._ask("> ").lower()
            if command == "terminate":
                print("Round terminated manually.")
                break
            if command == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                if self._wait_while_paused() == "terminate":
                    print("Round terminated manually.")
                    break
                print("Resuming lottery...")

            print(f"Currently drawing the {_ordinal(drawn + 1)} winner...")
            winner = lottery.draw_one(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            drawn += 1
            self.result_manager.add_winner(winner, prize)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        lottery.finish_round(prize)
        print(f"Round finished: {drawn} winner(s) drawn for {prize.name}.")

    def _wait_while_paused(self):
        while True:
            command = self._ask("(paused) > ").lower()
            if command == "continue":
                return "continue"
            if command == "terminate":
                return "terminate"
            print("Unknown command. Type 'continue' or 'terminate'.")

    # ----- results ----------------------------------------------------------

    def _show_summary(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        winners_map = self.result_manager.get_winners_by_prize(sort_prizes_by_level(prizes))
        print("\n=== Winner List ===")
        for prize_name, winners in winners_map.items():
            print(f"\n{prize_name}")
            if not winners:
                print("  (no winners)")
            for winner in winners:
                print(
                    f"  {winner.winning_order}. {winner.user.name} "
                    f"({winner.user.department})"
                )

    def _export(self):
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        _, message = self.result_manager.export_to_csv(prizes)
        print(message)


def main():
    """Run the interactive lottery program."""
    try:
        LotteryCLI().run()
    except (KeyboardInterrupt, EOFError):
        print("\nExiting.")
