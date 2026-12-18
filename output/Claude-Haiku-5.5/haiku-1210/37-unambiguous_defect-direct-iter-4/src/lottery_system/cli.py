"""Command-line interface for the lottery system."""

from lottery_system.config import LI_BIN, CHENG_RU_GROUP
from lottery_system.models import Prize, User
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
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

    # ----- entry ---------------------------------------------------------
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building Smart Lottery System")
        print("=" * 60)
        users = self._setup_list()
        if users is None:
            print("Exiting.")
            return
        self.users = users
        self._prize_menu()
        print("Goodbye!")

    # ----- list setup ----------------------------------------------------
    def _setup_list(self) -> list[User] | None:
        while True:
            print("\n--- Participant List ---")
            print("1. Load built-in default list")
            print("2. Upload custom txt list")
            print("0. Exit")
            choice = input("Select: ").strip()

            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = input("Enter txt file path (format: Name,Department per line): ").strip()
                users, errors = self.list_manager.load_custom_list(path)
            elif choice == "0":
                return None
            else:
                print("Invalid option.")
                continue

            valid, duplicates = self.list_manager.validate_users(users)
            if errors or duplicates:
                print("\nValidation problems found:")
                for err in errors:
                    print(f"  {err}")
                for dup in duplicates:
                    print(f"  Duplicate Name: '{dup.name}' ({dup.department})")
                print(f"Valid entries: {len(valid)}")
                cmd = input(
                    "Type 'remove' to drop invalid data and continue, "
                    "or 'terminate' to cancel this upload: "
                ).strip().lower()
                if cmd != "remove":
                    print("Upload cancelled.")
                    continue

            if not valid:
                print("No valid participants found.")
                continue

            self._show_groups(valid)
            return valid

    def _show_groups(self, users: list[User]) -> None:
        info = self.list_manager.get_group_info(users)
        print(f"\nTotal valid participants: {len(users)}")
        print("Department groups:")
        for idx, (dept, count) in enumerate(info.items(), start=1):
            print(f"  {idx}. {dept}: {count} people")

    # ----- prize configuration -------------------------------------------
    def _prize_menu(self) -> None:
        while True:
            print("\n--- Prize Configuration ---")
            print("1. Load default prize library")
            print("2. Add custom prize")
            print("3. Show prizes")
            print("4. Reorder prizes")
            print("5. Start lottery")
            print("6. Show participant groups")
            print("0. Exit")
            choice = input("Select: ").strip()

            if choice == "1":
                for err in self.prize_manager.load_default_prizes():
                    print(err)
                print("Default prizes loaded.")
            elif choice == "2":
                self._add_prize_interactive()
            elif choice == "3":
                self._show_prizes()
            elif choice == "4":
                self._reorder_interactive()
            elif choice == "5":
                if not self.prize_manager.get_prizes():
                    print("No prizes configured yet.")
                    continue
                self._run_lottery()
                return
            elif choice == "6":
                self._show_groups(self.users)
            elif choice == "0":
                return
            else:
                print("Invalid option.")

    def _add_prize_interactive(self) -> None:
        name = input("Prize name: ").strip()
        if not name:
            print("Prize name must not be empty.")
            return
        quantity = self._ask_positive_int("Quantity: ")
        groups = self._ask_avoid_groups()
        drawer = input("Associated lottery person (blank for none): ").strip() or None
        try:
            self.prize_manager.add_prize(name, quantity, groups, drawer)
            print(f"Prize '{name}' added.")
        except ValueError as exc:
            print(f"Error: {exc}")

    def _ask_positive_int(self, prompt: str) -> int:
        while True:
            raw = input(prompt).strip()
            if raw.isdigit() and int(raw) >= 1:
                return int(raw)
            print("Please enter a positive integer.")

    def _ask_avoid_groups(self) -> list[str]:
        info = self.list_manager.get_group_info(self.users)
        keys = list(info.keys())
        if keys:
            print("Available groups:")
            for idx, dept in enumerate(keys, start=1):
                print(f"  {idx}. {dept}")
        raw = input(
            "Avoidance groups (comma-separated numbers or names, blank for none): "
        ).strip()
        if not raw:
            return []
        chosen: list[str] = []
        for token in raw.split(","):
            item = token.strip()
            if not item:
                continue
            if item.isdigit() and 1 <= int(item) <= len(keys):
                chosen.append(keys[int(item) - 1])
                continue
            match = next((k for k in keys if k.casefold() == item.casefold()), None)
            if match is None:
                print(f"Group '{item}' not found among participants; it will be used as given.")
                match = item
            chosen.append(match)
        return list(dict.fromkeys(chosen))

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return
        print("\nPrize sequence:")
        for idx, prize in enumerate(prizes, start=1):
            avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "None"
            drawer = prize.associated_drawer or "None"
            print(
                f"  {idx}. {prize.name} | Quantity: {prize.quantity} | "
                f"Avoid groups: {avoid} | Lottery person: {drawer}"
            )

    def _reorder_interactive(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("Need at least two prizes to reorder.")
            return
        self._show_prizes()
        raw = input("Enter new order as serial numbers (e.g. '3 1 2'): ").strip()
        tokens = raw.replace(",", " ").split()
        try:
            order = [int(t) for t in tokens]
        except ValueError:
            print("Invalid input: please enter numbers only.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Prize order updated.")
            self._show_prizes()
        else:
            print(f"Invalid order. Provide each number 1-{len(prizes)} exactly once.")

    # ----- lottery -------------------------------------------------------
    def _describe_rules(self, prize: Prize, lottery: LotteryManager) -> str:
        parts = ["previous winners excluded"]
        drawer = prize.associated_drawer or ""
        if drawer.strip().casefold() == LI_BIN.casefold():
            parts.append("special rule for Li Bin: avoidance groups not applied")
        elif lottery.is_cheng_ru_protection_active(prize):
            parts.append(
                f"Cheng Ru group protection active: only '{CHENG_RU_GROUP}' members eligible"
            )
        elif prize.avoid_groups:
            parts.append("avoid groups: " + ", ".join(prize.avoid_groups))
        if drawer:
            parts.append(f"lottery person: {drawer}")
        return "; ".join(parts)

    def _wait_for_draw(self) -> str:
        while True:
            cmd = input("[Enter] draw next | 'pause' | 'terminate' : ").strip().lower()
            if cmd in ("", "continue"):
                return "draw"
            if cmd == "terminate":
                return "terminate"
            if cmd == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to skip this round.")
                while True:
                    sub = input("(paused) > ").strip().lower()
                    if sub == "continue":
                        return "draw"
                    if sub == "terminate":
                        return "terminate"
                    print("Type 'continue' or 'terminate'.")
            print("Unknown command.")

    def _run_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        lottery = LotteryManager(self.users)

        for round_no, prize in enumerate(prizes, start=1):
            print(f"\n=== Round {round_no}: {prize.name} ===")
            print(f"Quantity: {prize.quantity}")
            print("Rule: " + self._describe_rules(prize, lottery))

            round_winners = []
            for i in range(1, prize.quantity + 1):
                command = self._wait_for_draw()
                if command == "terminate":
                    print("Round terminated; remaining winners for this prize are skipped.")
                    break
                print(f"Currently drawing the {ordinal(i)} winner...")
                winner = lottery.draw_one(prize)
                if winner is None:
                    print("No eligible candidates remain for this prize; round ends.")
                    break
                self.result_manager.add_winner(winner, prize)
                round_winners.append(winner)
                print(
                    f"Congratulations {winner.name} ({winner.department}) "
                    f"for winning {prize.name}!"
                )
            lottery.finish_round(prize)

            print(f"\n--- Round {round_no} results ---")
            if not round_winners:
                print("  (no winners)")
            for order, winner in enumerate(round_winners, start=1):
                print(f"  {order}. {winner.name} ({winner.department})")

        self._show_final_results(prizes)

    def _show_final_results(self, prizes: list[Prize]) -> None:
        summary = self.result_manager.get_winners_by_prize(prizes)
        print("\n=== Final Winner List (by prize level) ===")
        for prize_name, winners in summary.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
            for order, w in enumerate(winners, start=1):
                print(f"  {order}. {w.user.name} ({w.user.department})")

        answer = input("\nExport winner list to txt file? (y/n): ").strip().lower()
        if answer == "y":
            _, message = self.result_manager.export_to_csv(prizes)
            print(message)
        print("Lottery finished.")


def main() -> None:
    try:
        LotteryCLI().run()
    except (EOFError, KeyboardInterrupt):
        print("\nInterrupted. Exiting.")


if __name__ == "__main__":
    main()
