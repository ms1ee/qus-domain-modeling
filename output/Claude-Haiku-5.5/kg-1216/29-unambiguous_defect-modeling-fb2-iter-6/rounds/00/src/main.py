"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import sys
from typing import Callable, Dict, List, Optional

import config
from display import DisplayManager
from input_manager import InputError, InputManager
from order_model import STATUS_COMPLETED
from system import OrderSubmissionError, SystemManager, init_system

logger = logging.getLogger("dispatch")

DEFAULT_SAVE_PATH = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 1000


class DispatchApp:
    """Interactive command loop tying together system, display and input."""

    def __init__(self, system: Optional[SystemManager] = None,
                 display: Optional[DisplayManager] = None,
                 inputs: Optional[InputManager] = None) -> None:
        """Create the application.

        Args:
            system: System manager; initialised with ``init_system`` if omitted.
            display: Display manager; created if omitted.
            input_manager: Input manager; created if omitted.
        """
        self.system = system if system is not None else init_system()
        self.display = display if display is not None else DisplayManager()
        self.inputs = inputs if inputs is not None else InputManager()
        self.handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the user quits or input ends."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = input("dispatch> ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            if line == "!!":
                last = self.inputs.last_command()
                if last is None:
                    print("No previous command.")
                    continue
                line = last
                print(f"Repeating: {line}")
            try:
                name, args = self.inputs.parse_command(line)
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            try:
                self.handlers[name](args)
                self.inputs.record(line)
            except InputError as exc:
                print(f"Input error: {exc}")
            except OrderSubmissionError as exc:
                print(f"Order rejected: {exc}")
            except ValueError as exc:
                print(f"Invalid value: {exc}")
            except Exception:  # keep the session alive on unexpected faults
                logger.exception("Unexpected failure while running '%s'", name)
                print("An internal error occurred; the system state has been preserved.")
        print("Goodbye.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Submit an order: ``start rx ry cx cy`` or interactive prompt."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
        result = self.system.submit_order(coords[:2], coords[2:])
        print(self.display.render_route(result))
        print(self.display.render_map(
            riders=[result["rider"]],
            route=result["route"],
            orders=[result["order"]],
        ))

    def cmd_status(self, args: List[str]) -> None:
        """Show funds, rider count and per-rider details."""
        print(self.display.render_status(self.system))

    def cmd_orders(self, args: List[str]) -> None:
        """Show the table of all orders."""
        print(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Show the status-change log for all riders."""
        print(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Show the ASCII map with riders and active orders."""
        print(self.display.render_map(
            riders=self.system.riders,
            orders=self.system.order_manager.active_orders(),
        ))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise InputError("tick count must be an integer.") from None
        if not 1 <= steps <= MAX_TICKS_PER_COMMAND:
            raise InputError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}.")
        for _ in range(steps):
            report = self.system.tick()
            for order in report["completed"]:
                print(f"[t={report['tick']}] Order #{order.id} delivered by rider "
                      f"{order.rider_id} (time {order.time_taken}, "
                      f"distance {order.distance:.0f})")
        print(f"Tick {self.system.current_tick}. Funds: {self.system.funds}. "
              f"Active orders: {len(self.system.order_manager.active_orders())}.")

    def cmd_save(self, args: List[str]) -> None:
        """Persist the current state to a JSON file."""
        path = args[0] if args else DEFAULT_SAVE_PATH
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        history = self.inputs.command_history
        if not history:
            print("No commands recorded yet.")
            return
        for index, line in enumerate(history, start=1):
            print(f"{index:>4}  {line}")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(self.display.render_help())

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Unused command-line arguments (reserved for future options).

    Returns:
        Process exit code.
    """
    logging.basicConfig(level=logging.WARNING,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    try:
        import readline  # noqa: F401  (enables line editing and history when available)
    except ImportError:
        pass
    app = DispatchApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
