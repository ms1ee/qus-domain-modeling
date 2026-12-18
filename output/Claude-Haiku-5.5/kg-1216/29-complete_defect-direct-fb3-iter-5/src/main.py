"""Command-line entry point for the food delivery dispatch simulator.

Run with: python src/main.py [--config FILE] [--state FILE] [--log-level LEVEL]
"""

import argparse
import logging
import sys
from typing import Any, Callable, Dict, List, Optional

import config
from display import DisplayManager
from input_manager import InputManager
from system import SystemManager, init_system

LOGGER = logging.getLogger("dispatch")

BANNER = (
    "=== Food Delivery Order Dispatch System ===\n"
    "Type 'help' for commands, 'quit' to exit."
)


class DispatchCLI:
    """Interactive command loop tying together system, display, and input.

    Attributes:
        system: The SystemManager controlling the simulation.
        display: DisplayManager for all output rendering.
        inputs: InputManager for reading and parsing commands.
        state_path: File to save state to on exit, or None to disable.
    """

    def __init__(
        self,
        system: SystemManager,
        display: DisplayManager,
        inputs: InputManager,
        state_path: Optional[str],
    ) -> None:
        """Store collaborators and build the command table."""
        self.system = system
        self.display = display
        self.inputs = inputs
        self.state_path = state_path
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def run(self) -> None:
        """Run the main loop until the system stops or input ends."""
        print(BANNER)
        while self.system.running:
            try:
                line = self.inputs.read_command()
            except (EOFError, KeyboardInterrupt):
                print()
                self.system.stop()
                break
            except ValueError as exc:
                print(f"Input error: {exc}")
                continue
            if not line:
                continue
            try:
                self.execute(line)
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception:  # noqa: BLE001 - keep the session alive
                LOGGER.exception("Unexpected failure while executing %r", line)
                print("An internal error occurred; the state was preserved. "
                      "See the log for details.")
        self._save()

    def execute(self, line: str) -> None:
        """Parse and run a single command line.

        Args:
            line: Raw command text.
        """
        command, args = InputManager.parse_command(line)
        if command == "unknown":
            print(f"Unknown command {args[0]!r}. Type 'help' for the list.")
            return
        handler = self._handlers.get(command)
        if handler is None:
            return
        handler(args)

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Create an order, dispatch it, and show the route map."""
        if args:
            coords = InputManager.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
        rx, ry, cx, cy = coords

        result = self.system.process_order(rx, ry, cx, cy)
        order = result["order"]
        rider = result["rider"]

        if result["new_riders"]:
            ids = ", ".join(f"#{r.rider_id}" for r in result["new_riders"])
            print(f"New rider added: {ids} (funds now {self.system.funds}).")
        print(f"Order #{order.id} created at tick {order.start_time}.")
        print(f"  Restaurant: input {order.raw_res} -> grid centre {order.res_pos}")
        print(f"  Customer:   input {order.raw_cus} -> grid centre {order.cus_pos}")

        if rider is None:
            print("No rider is available to accept this order right now.")
            return

        print(f"Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick).")
        print(self.display.render_map(self.system.riders, [order], result["trace"]))
        print(self.display.render_route_summary(order, rider, result["ticks"]))
        for other in result["other_completed"]:
            print(f"Also delivered during simulation: order #{other.id} "
                  f"(rider #{other.rider_id}).")

    def _cmd_status(self, args: List[str]) -> None:
        """Print the system status snapshot."""
        print(self.display.render_status(
            self.system.funds, self.system.tick_count, self.system.riders))

    def _cmd_orders(self, args: List[str]) -> None:
        """Print all orders."""
        print(self.display.render_orders(self.system.order_manager.orders))

    def _cmd_riders(self, args: List[str]) -> None:
        """Print the rider status-change log."""
        print(self.display.render_rider_log(self.system.riders))

    def _cmd_map(self, args: List[str]) -> None:
        """Print the current map with riders and active orders."""
        print(self.display.render_map(
            self.system.riders, self.system.order_manager.active_orders))

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by one or more ticks."""
        count = InputManager.parse_count(args)
        for _ in range(count):
            for order in self.system.tick():
                print(f"Tick {self.system.tick_count}: order #{order.id} delivered "
                      f"by rider #{order.rider_id}.")
        print(f"Simulated tick is now {self.system.tick_count}.")

    def _cmd_history(self, args: List[str]) -> None:
        """Print the command history."""
        history = self.inputs.history
        if not history:
            print("No commands in history.")
            return
        for index, entry in enumerate(history, start=1):
            print(f"{index:>4}  {entry}")

    def _cmd_help(self, args: List[str]) -> None:
        """Print the help text."""
        print(self.display.render_help())

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()
        print("Goodbye.")

    def _save(self) -> None:
        """Persist the system state if a state file is configured."""
        if not self.state_path:
            return
        try:
            config.save_state(self.state_path, self.system.to_dict())
            print(f"State saved to {self.state_path}.")
        except OSError as exc:
            LOGGER.error("Could not save state to %s: %s", self.state_path, exc)
            print(f"Warning: could not save state: {exc}")


def parse_args(argv: Optional[List[str]] = None) -> Any:
    """Parse command-line arguments.

    Args:
        argv: Argument list (defaults to sys.argv[1:]).

    Returns:
        The parsed argparse namespace.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator.")
    parser.add_argument("--config", default="dispatch_config.json",
                        help="JSON file with system parameter overrides.")
    parser.add_argument("--state", default="dispatch_state.json",
                        help="File to save state to on exit (empty string disables).")
    parser.add_argument("--log-level", default="WARNING",
                        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
                        help="Logging verbosity.")
    parser.add_argument("--log-file", default=None,
                        help="Write logs to this file instead of stderr.")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list for testing.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    handler_kwargs = {"filename": args.log_file} if args.log_file else {"stream": sys.stderr}
    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        **handler_kwargs,
    )
    settings = config.load_config(args.config)
    system = init_system(settings)
    cli = DispatchCLI(system, DisplayManager(), InputManager(), args.state or None)
    cli.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
