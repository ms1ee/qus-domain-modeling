"""Command-line interface for the team building lottery system."""

import re

from lottery_system.models import (
    DRAWER_CHEN_QIXIAN,
    DRAWER_JIN_DUO,
    DRAWER_LI_BIN,
    DRAWER_MA_JIAQI,
    Prize,
)
from lottery_system.services.list_manager import ListManager
from lottery_system.services.lottery_manager import LotteryManager
from lottery_system.services.prize_manager import PrizeManager

KNOWN_DRAWERS = [DRAWER_LI_BIN, DRAWER_CHEN_QIXIAN, DRAWER_JIN_DUO, DRAWER_MA_JIAQI]


def ask(prompt: str = "") -> str:
    """Read a stripped line from stdin; exit gracefully on end-of-input."""
    try:
        return input(prompt).strip()
    except EOFError:
        print()
        raise SystemExit(0)


def ordinal(n: int) -> str:
    if 10 <= n % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def describe_rule(prize: Prize) -> str:
    """Human-readable rule description for a prize round."""
    parts: list[str] = []
    drawer = prize.associated_drawer
    is_li_bin = bool(drawer) and drawer.casefold() == DRAWER_LI_BIN.casefold()
    is_ma = bool(drawer) and drawer.casefold() == DRAWER_MA_JIAQI.casefold()

    if is_li_bin:
        parts.append("Only previous winners are excluded (avoidance groups do not apply).")
    else:
        parts.append("Previous winners are excluded.")
        if prize.avoid_groups:
            parts.append(
                "Members of avoidance groups ["
                + ", ".join(prize.avoid_groups)
                + "] are drawn only after other members."
            )
    if is_ma:
        parts.append(
            "Cheng Ru group protection: if the last two Chen Qixian/Jin Duo draws had no "
            "Cheng Ru group winner, only Cheng Ru group members are eligible."
        )
    if drawer:
        parts.append(f"Associated lottery person: {drawer}.")
    return " ".join(parts)


class LotterySystemCLI:
    """Interactive console application."""

    def __init__(self):
        self.list_manager = ListManager()
        self.prize_manager = PrizeManager()
        self.users = []
        self.groups: list[str] = []
        self.lottery: LotteryManager | None = None

    # ------------------------------------------------------------------ #
    # Entry
    # ------------------------------------------------------------------ #
    def run(self) -> None:
        print("=" * 60)
        print("  Company Team Building - Smart Lottery System")
        print("=" * 60)
        while True:
            print("\n=== Main Menu ===")
            print("1. Load participant list")
            print("2. Configure prizes")
            print("3. Start lottery")
            print("0. Exit")
            choice = ask("Select: ")
            if choice == "1":
                self.load_participants()
            elif choice == "2":
                self.configure_prizes()
            elif choice == "3":
                self.start_lottery()
            elif choice == "0":
                print("Goodbye!")
                return
            else:
                print("Invalid option, please try again.")

    # ------------------------------------------------------------------ #
    # List management
    # ------------------------------------------------------------------ #
    def load_participants(self) -> None:
        print("\n--- Load Participant List ---")
        print("1. Built-in default team building list")
        print("2. Upload custom txt list (format per line: Name,Department Group)")
        choice = ask("Select: ")
        if choice == "1":
            users, errors = self.list_manager.load_default_list()
        elif choice == "2":
            path = ask("Path to txt file: ")
            users, errors = self.list_manager.load_custom_list(path)
        else:
            print("Invalid option.")
            return

        if errors:
            print(f"\nFound {len(errors)} problem(s):")
            for err in errors:
                print("  -", err)
            print("Enter 'c' to remove the invalid data and continue,")
            print("or 't' to terminate the upload.")
            if ask("Choice [c/t]: ").lower() != "c":
                print("Upload terminated.")
                return

        valid, duplicates = self.list_manager.validate_users(users)
        if duplicates:
            print(f"\nFound {len(duplicates)} duplicate name(s):")
            for user in duplicates:
                print(f"  - {user.name} ({user.department})")
            print("Enter 'y' to remove duplicates (keep first occurrence),")
            print("or 't' to terminate the upload.")
            if ask("Choice [y/t]: ").lower() != "y":
                print("Upload terminated.")
                return

        if not valid:
            print("No valid participants were loaded.")
            return

        self.users = valid
        self.lottery = None
        info = self.list_manager.get_group_info(self.users)
        self.groups = list(info.keys())
        print(f"\nLoaded {len(self.users)} participant(s).")
        self.show_groups()

    def show_groups(self) -> None:
        if not self.users:
            print("No participants loaded.")
            return
        info = self.list_manager.get_group_info(self.users)
        print("\nDepartment groups:")
        for i, (dept, count) in enumerate(info.items(), start=1):
            print(f"  {i}. {dept}: {count} people")

    def parse_group_selection(self, text: str) -> list[str]:
        """Parse comma-separated group numbers or names. Raises ValueError on invalid input."""
        selected: list[str] = []
        for part in re.split(r"[,，]", text):
            part = part.strip()
            if not part:
                continue
            if part.isdigit():
                idx = int(part)
                if not 1 <= idx <= len(self.groups):
                    raise ValueError(f"Group number out of range: {part}")
                group = self.groups[idx - 1]
            elif part in self.groups:
                group = part
            else:
                raise ValueError(f"Unknown group: {part}")
            if group not in selected:
                selected.append(group)
        return selected

    # ------------------------------------------------------------------ #
    # Prize configuration
    # ------------------------------------------------------------------ #
    def configure_prizes(self) -> None:
        while True:
            prizes = self.prize_manager.get_prizes()
            print("\n--- Prize Configuration ---")
            if not prizes:
                print("(no prizes configured)")
            for i, prize in enumerate(prizes, start=1):
                avoid = ", ".join(prize.avoid_groups) if prize.avoid_groups else "none"
                drawer = prize.associated_drawer or "none"
                print(
                    f"{i}. {prize.name} x{prize.quantity} | avoid groups: {avoid} "
                    f"| lottery person: {drawer}"
                )
            print("\na. Add custom prize")
            print("d. Load default prize library")
            print("g. Set avoidance groups for a prize")
            print("p. Set lottery person for a prize")
            print("r. Reorder lottery rounds")
            print("b. Back to main menu")
            choice = ask("Select: ").lower()
            if choice == "a":
                self._add_prize_interactive()
            elif choice == "d":
                errors = self.prize_manager.load_default_prizes()
                for err in errors:
                    print("  -", err)
                print("Default prizes loaded.")
            elif choice == "g":
                self._set_avoid_interactive()
            elif choice == "p":
                self._set_drawer_interactive()
            elif choice == "r":
                self._reorder_interactive()
            elif choice == "b":
                return
            else:
                print("Invalid option.")

    def _pick_prize_index(self) -> int | None:
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("No prizes configured.")
            return None
        text = ask(f"Prize number (1-{len(prizes)}): ")
        if not text.isdigit() or not 1 <= int(text) <= len(prizes):
            print("Invalid prize number.")
            return None
        return int(text) - 1

    def _add_prize_interactive(self) -> None:
        name = ask("Prize name: ")
        qty_text = ask("Quantity: ")
        if not qty_text.isdigit() or int(qty_text) <= 0:
            print("Quantity must be a positive integer.")
            return
        print("Known lottery persons:", ", ".join(KNOWN_DRAWERS))
        drawer = ask("Associated lottery person (blank for none, or type a name): ") or None
        groups: list[str] = []
        if self.groups:
            print("Department groups:")
            for i, g in enumerate(self.groups, start=1):
                print(f"  {i}. {g}")
            text = ask("Avoidance groups (numbers or names, comma-separated, blank for none): ")
            try:
                groups = self.parse_group_selection(text) if text else []
            except ValueError as exc:
                print(f"Invalid group selection: {exc}")
                return
        try:
            self.prize_manager.add_prize(name, int(qty_text), groups, drawer)
            print(f"Prize added: {name}")
        except ValueError as exc:
            print(f"Cannot add prize: {exc}")

    def _set_avoid_interactive(self) -> None:
        if not self.groups:
            print("Load the participant list first.")
            return
        idx = self._pick_prize_index()
        if idx is None:
            return
        for i, g in enumerate(self.groups, start=1):
            print(f"  {i}. {g}")
        text = ask("Avoidance groups (numbers or names, comma-separated, blank to clear): ")
        try:
            groups = self.parse_group_selection(text) if text else []
        except ValueError as exc:
            print(f"Invalid group selection: {exc}")
            return
        self.prize_manager.set_avoid_groups(idx, groups)
        print("Avoidance groups updated.")

    def _set_drawer_interactive(self) -> None:
        idx = self._pick_prize_index()
        if idx is None:
            return
        print("Known lottery persons:", ", ".join(KNOWN_DRAWERS))
        drawer = ask("Lottery person (blank to clear): ")
        self.prize_manager.set_associated_drawer(idx, drawer or None)
        print("Lottery person updated.")

    def _reorder_interactive(self) -> None:
        prizes = self.prize_manager.get_prizes()
        if len(prizes) < 2:
            print("Need at least two prizes to reorder.")
            return
        print(f"Enter the new order as serial numbers (1-{len(prizes)}), e.g. '{' '.join(str(i) for i in range(len(prizes), 0, -1))}'.")
        text = ask("New order: ")
        try:
            order = [int(x) for x in re.split(r"[,\s]+", text) if x]
        except ValueError:
            print("Serial numbers must be integers.")
            return
        if self.prize_manager.reorder_prizes(order):
            print("Lottery sequence updated.")
        else:
            print("Invalid order: every prize number must appear exactly once.")

    # ------------------------------------------------------------------ #
    # Lottery process
    # ------------------------------------------------------------------ #
    def start_lottery(self) -> None:
        if not self.users:
            print("Load the participant list first.")
            return
        prizes = self.prize_manager.get_prizes()
        if not prizes:
            print("Configure at least one prize first.")
            return

        self.lottery = LotteryManager(self.users)
        total = len(prizes)
        for idx, prize in enumerate(prizes, start=1):
            self._run_round(idx, total, prize)

        print("\n" + "=" * 60)
        print("All lottery rounds completed.")
        self._show_summary(prizes)
        self._export(prizes)

    def _run_round(self, idx: int, total: int, prize: Prize) -> None:
        assert self.lottery is not None
        print("\n" + "-" * 60)
        print(f"Round {idx}/{total}: {prize.name}")
        print(f"Quantity: {prize.quantity}")
        print(f"Rule: {describe_rule(prize)}")
        print("-" * 60)

        round_winners = []
        for n in range(1, prize.quantity + 1):
            action = self._await_action()
            if action == "terminate":
                print("Current round terminated early.")
                break
            print(f"Currently drawing the {ordinal(n)} winner...")
            winner = self.lottery.draw_winner(prize)
            if winner is None:
                print("No eligible participants remain for this prize. Round ends.")
                break
            round_winners.append(winner)
            print(f"Congratulations {winner.name} ({winner.department}) for winning {prize.name}!")

        print(f"\nResults of round {idx} ({prize.name}) in winning order:")
        if not round_winners:
            print("  (no winners)")
        for i, w in enumerate(round_winners, start=1):
            print(f"  {i}. {w.name} ({w.department})")

    def _await_action(self) -> str:
        """Wait for the operator before the next draw. Returns 'draw' or 'terminate'."""
        while True:
            cmd = ask("Press Enter to draw (or 'pause' / 'terminate'): ").lower()
            if cmd == "":
                return "draw"
            if cmd == "terminate":
                return "terminate"
            if cmd == "pause":
                print("Lottery paused. Type 'continue' to resume or 'terminate' to end this round.")
                while True:
                    sub = ask("(paused) > ").lower()
                    if sub == "continue":
                        print("Lottery resumed.")
                        return "draw"
                    if sub == "terminate":
                        return "terminate"
                    print("Unknown command. Use 'continue' or 'terminate'.")
            if cmd == "continue":
                print("Lottery is not paused.")
                continue
            print("Unknown command.")

    def _show_summary(self, prizes: list[Prize]) -> None:
        assert self.lottery is not None
        grouped = self.lottery.result_manager.get_winners_by_prize(prizes)
        print("\n=== Final Winner List (by prize level, then winning order) ===")
        for prize_name, winners in grouped.items():
            print(f"\n{prize_name}:")
            if not winners:
                print("  (no winners)")
            for w in winners:
                print(f"  {w.order}. {w.user.name} ({w.user.department}) - {prize_name}")

    def _export(self, prizes: list[Prize]) -> None:
        assert self.lottery is not None
        choice = ask("\nExport winner list to txt (CSV format)? [y/n]: ").lower()
        if choice != "y":
            return
        success, message = self.lottery.result_manager.export_to_csv(prizes)
        print(message)


def main() -> None:
    try:
        LotterySystemCLI().run()
    except (KeyboardInterrupt, SystemExit):
        print("\nExited.")
