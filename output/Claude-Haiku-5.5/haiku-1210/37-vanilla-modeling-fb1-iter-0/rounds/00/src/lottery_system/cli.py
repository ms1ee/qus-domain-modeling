"""Interactive command-line interface for the lottery system."""

from __future__ import annotations

from typing import Callable

from lottery_system.config import FALLBACK_DRAWER, KNOWN_DRAWERS
from lottery_system.models import Prize
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager

BANNER = "=" * 60 + "\n  Company Team Building Smart Lottery System\n" + "=" * 60


def ordinal(n: int) -> str:
    """Return the English ordinal form of a positive integer, e.g. 1st, 2nd, 11th."""
    if 11 <= n % 100 <= 13:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


class LotteryCLI:
    """Drives the full lottery process through the command line."""

    def __init__(
        self,
        input_func: Callable[[str], str] = input,
        output_func: Callable[[str], None] = print,
    ) -> None:
        self._input = input_func
        self._print = output_func
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ helpers
    def _ask(self, prompt: str) -> str:
        return self._input(prompt).strip()

    def _ask_yes_no(self, prompt: str) -> bool:
        return self._ask(prompt).lower() in ("y", "yes")

    def _ask_int(self, prompt: str, minimum: int = 1) -> int:
        while True:
            raw = self._ask(prompt)
            try:
                value = int(raw)
            except ValueError:
                self._print("Please enter a whole number.")
                continue
            if value < minimum:
                self._print(f"Please enter a number greater than or equal to {minimum}.")
                continue
            return value

    # --------------------------------------------------------------- main flow
    def run(self) -> None:
        self._print("\n" + BANNER)
        if not self._setup_participants():
            self._print("No participant list loaded. Exiting.")
            return
        self._show_groups()
        self._setup_prizes()
        self._arrange_prizes()
        self._run_lottery()
        self._show_summary()
        self._export()
        self._print("\nThank you. The lottery is finished.")

    # ------------------------------------------------------ participant setup
    def _setup_participants(self) -> bool:
        while True:
            self._print("\n[1] Built-in default team building list")
            self._print("[2] Upload custom txt list (format: Name,Department Group per line)")
            self._print("[q] Quit")
            choice = self._ask("Select list source: ").lower()

            if choice == "q":
                return False
            if choice == "1":
                users, errors = self.list_manager.load_default_list()
            elif choice == "2":
                path = self._ask("Enter the path of the txt file: ")
                users, errors = self.list_manager.load_custom_list(path)
            else:
                self._print("Invalid option, please try again.")
                continue

            if errors:
                self._print(f"Found {len(errors)} problem(s) in the list:")
                for error in errors:
                    self._print(f"  {error}")
                action = self._ask(
                    "[r] Remove invalid lines and continue  [t] Terminate upload: "
                ).lower()
                if action != "r":
                    self._print("Upload terminated.")
                    continue

            valid, duplicates = self.list_manager.validate_users(users)
            if duplicates:
                self._print("Duplicate names detected:")
                for user in duplicates:
                    self._print(f"  Duplicate: {user.name} ({user.department})")
                action = self._ask(
                    "[r] Remove duplicates and continue  [t] Terminate upload: "
                ).lower()
                if action != "r":
                    self._print("Upload terminated.")
                    continue
                users = valid

            if not users:
                self._print("No valid participants were loaded. Please try again.")
                continue

            self.users = users
            self._print(f"Loaded {len(self.users)} participants.")
            return True

    def _show_groups(self) -> None:
        counts = self.list_manager.get_group_info(self.users)
        self._print("\nValid department groups:")
        for group, count in counts.items():
            self._print(f"  {group}: {count} member(s)")
        self._print(f"Total: {len(self.users)} participant(s) in {len(counts)} group(s)")

    # ----------------------------------------------------------- prize setup
    def _setup_prizes(self) -> None:
        for error in self.prize_manager.load_default_prizes():
            self._print(error)
        self._print("\nPreset prizes loaded.")
        while True:
            self._show_prizes()
            if not self._ask_yes_no("Add a custom prize? [y/N]: "):
                break
            self._add_custom_prize()

    def _add_custom_prize(self) -> None:
        name = self._ask("Prize name: ")
        quantity = self._ask_int("Quantity: ")
        groups = self._select_avoid_groups()
        drawer = self._select_drawer()
        try:
            prize = self.prize_manager.add_prize(name, quantity, groups, drawer)
            self._print(f"Prize added: {prize.name}")
        except ValueError as exc:
            self._print(f"Could not add prize: {exc}")

    def _select_avoid_groups(self) -> list[str]:
        groups = list(self.list_manager.get_group_info(self.users).keys())
        self._print("Department groups:")
        for idx, group in enumerate(groups, start=1):
            self._print(f"  {idx}. {group}")
        raw = self._ask(
            "Avoidance groups (numbers or names, comma-separated; Enter for none): "
        )
        if not raw:
            return []
        selected: list[str] = []
        for token in raw.split(","):
            item = token.strip()
            if not item:
                continue
            if item.isdigit() and 1 <= int(item) <= len(groups):
                group = groups[int(item) - 1]
            else:
                matches = [g for g in groups if g.lower() == item.lower()]
                if not matches:
                    self._print(f"Unknown group '{item}', ignored.")
                    continue
                group = matches[0]
            if group not in selected:
                selected.append(group)
        return selected

    def _select_drawer(self) -> str | None:
        self._print("Associated lottery persons:")
        for idx, drawer in enumerate(KNOWN_DRAWERS, start=1):
            self._print(f"  {idx}. {drawer}")
        raw = self._ask("Associated lottery person (number or name, Enter for none): ")
        if not raw:
            return None
        if raw.isdigit() and 1 <= int(raw) <= len(KNOWN_DRAWERS):
            return KNOWN_DRAWERS[int(raw) - 1]
        return raw

    def _describe_prize(self, prize: Prize) -> str:
        groups = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
        drawer = prize.associated_drawer or "none"
        return f"quantity {prize.quantity}, avoid groups: {groups}, lottery person: {drawer}"

    def _show_prizes(self) -> None:
        prizes = self.prize_manager.get_prizes()
        self._print("\nCurrent round order:")
        if not prizes:
            self._print("  (no prizes)")
        for idx, prize in enumerate(prizes, start=1):
            self._print(f"  {idx}. {prize.name} - {self._describe_prize(prize)}")

    def _arrange_prizes(self) -> None:
        if not self.prize_manager.get_prizes():
            return
        while True:
            self._show_prizes()
            raw = self._ask(
                "Enter new round order as serial numbers separated by spaces (Enter to keep): "
            )
            if not raw:
                return
            try:
                order = [int(x) for x in raw.split()]
            except ValueError:
                self._print("Invalid input: please enter serial numbers only.")
                continue
            if self.prize_manager.reorder_prizes(order):
                self._print("Round order updated.")
                return
            self._print("Invalid order: each serial number must appear exactly once.")

    # ---------------------------------------------------------- lottery run
    def _run_lottery(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            self._print("No prizes configured. Nothing to draw.")
            return
        self.lottery = LotteryManager(self.users)
        self._print("\n=== Lottery started ===")
        for seq, prize in enumerate(prizes, start=1):
            self._run_round(seq, prize)
        self._print("\n=== All rounds completed ===")

    def _run_round(self, seq: int, prize: Prize) -> None:
        lottery = self.lottery
        assert lottery is not None
        self._print(f"\n--- Round {seq}: {prize.name} ---")
        self._print(f"Quantity: {prize.quantity}")
        self._print(f"Rules: {lottery.get_rule_description(prize)}")
        if prize.associated_drawer == FALLBACK_DRAWER and lottery.fallback_active():
            self._print("Note: fallback protection is active for this round.")

        round_winners = []
        drawn = 0
        paused = False
        while drawn < prize.quantity:
            if paused:
                cmd = self._ask(
                    "Paused. Type 'continue' to resume or 'terminate' to skip this round: "
                ).lower()
            else:
                cmd = self._ask(
                    f"Currently drawing the {ordinal(drawn + 1)} winner. "
                    f"Press Enter to draw, or type 'pause' / 'terminate': "
                ).lower()

            if cmd == "terminate":
                self._print("Round terminated. Remaining draws are skipped.")
                break
            if cmd == "continue":
                if paused:
                    paused = False
                    self._print("Lottery resumed.")
                else:
                    self._print("Lottery is not paused.")
                continue
            if cmd == "pause":
                if paused:
                    self._print("Lottery is already paused.")
                else:
                    paused = True
                    self._print("Lottery paused.")
                continue
            if paused:
                if cmd:
                    self._print("Lottery is paused. Type 'continue' or 'terminate'.")
                continue
            if cmd:
                self._print(f"Unknown command '{cmd}'.")
                continue

            winner = lottery.draw_one(prize)
            if winner is None:
                self._print("No eligible participants remain for this prize. Round ends early.")
                break
            drawn += 1
            round_winners.append(winner)
            self._print(
                f"Congratulations {winner.user.name} ({winner.user.department}) "
                f"for winning {prize.name}"
            )

        self._print(f"\nResults of round {seq} ({prize.name}):")
        if not round_winners:
            self._print("  (no winners in this round)")
        for winner in round_winners:
            self._print(
                f"  {winner.winning_order}. {winner.user.name} ({winner.user.department})"
            )

    # ----------------------------------------------------- summary & export
    def _show_summary(self) -> None:
        if self.lottery is None:
            return
        prizes = self.prize_manager.get_prizes()
        winners = self.lottery.result_manager.get_ranked_winners(prizes)
        self._print("\n=== Final winner list (by prize level, then winning order) ===")
        if not winners:
            self._print("No winners.")
            return
        self._print(f"{'Name':<16}{'Department':<32}Prize")
        for w in winners:
            self._print(f"{w.user.name:<16}{w.user.department:<32}{w.prize.name}")

    def _export(self) -> None:
        if self.lottery is None:
            return
        if not self._ask_yes_no("\nExport the winner list to a CSV-format txt file? [y/N]: "):
            return
        _, message = self.lottery.result_manager.export_to_csv(self.prize_manager.get_prizes())
        self._print(message)


def main() -> None:
    cli = LotteryCLI()
    try:
        cli.run()
    except (EOFError, KeyboardInterrupt):
        print("\nInterrupted. Exiting.")
