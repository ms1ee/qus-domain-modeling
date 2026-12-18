"""Command-line entry point of the food delivery dispatch simulator.

Each iteration of the main loop reads one command, executes it and then
advances the simulation by one tick.

Run with: ``python src/main.py [--config config.json] [--state data/state.json]``
"""

import argparse
import logging
import sys
from typing import Callable, Dict, List, Optional

import persistence
import system
from display import DisplayManager
from input_manager import HELP_TEXT, InputManager
from order import OrderManager
from order_model import grid_cell
from system import SystemManager

logger = logging.getLogger("dispatch")

BANNER = (
    "=====================================================\n"
    " Food Delivery Order Dispatch System (8x8 grid, 800u)\n"
    " Type 'help' for commands, 'quit' to exit.\n"
    "====================================================="
)


class Application:
    """Owns the CLI loop and routes commands to their handlers."""

    def __init__(self, state_path: str,
                 reader: Callable[[str], str] = input,
                 writer: Callable[..., None] = print) -> None:
        """Create the application.

        Args:
            state_path: Default file used by the ``save`` command.
            reader: Line reader (for testing or redirection).
            writer: Message writer.
        """
        self.state_path = state_path
        self.out = writer
        self.display = DisplayManager()
        self.orders = OrderManager()
        self.inputs = InputManager(reader, writer)
        self._handlers: Dict[str, Callable[[List[str]], None]] = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "history": self._cmd_history,
            "save": self._cmd_save,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    # ----- main loop ---------------------------------------------------------
    def run(self) -> int:
        """Run the interactive loop until the system stops.

        Returns:
            Process exit code (0 on normal exit).
        """
        self.out(BANNER)
        while SystemManager.is_running():
            try:
                line = self.inputs.read_command()
            except KeyboardInterrupt:
                self.out("\nInterrupted. Exiting.")
                break
            if line is None:
                self.out("\nEnd of input. Exiting.")
                break
            if line:
                try:
                    self.dispatch(line)
                except Exception as exc:  # error recovery: keep running
                    logger.exception("Command failed: %s", line)
                    self.out(f"Error: {exc}")
                    self._recover()
            if SystemManager.is_running():
                self.simulate_tick()
        return 0

    def dispatch(self, line: str) -> None:
        """Parse and execute one command line."""
        command, args = self.inputs.parse(line)
        handler = self._handlers.get(command)
        if handler is None:
            self.out(f"Unknown command '{command}'. Type 'help' for a list.")
            return
        handler(args)

    def simulate_tick(self) -> None:
        """Advance the simulation by one tick.

        Advances the clock, moves every rider (isolating failures per rider)
        and dispatches any queued orders.
        """
        SystemManager.advance_tick()
        for rider in list(SystemManager.get_riders()):
            try:
                rider.move()
            except Exception:
                logger.exception("Rider #%d failed to move", rider.rider_id)
        self.orders.dispatch_pending()

    def _recover(self) -> None:
        """Repair inconsistent state after an unexpected error."""
        issues = self.orders.check_consistency()
        for issue in issues:
            self.out(f"Recovered: {issue}")

    # ----- command handlers --------------------------------------------------
    def _cmd_start(self, args: List[str]) -> None:
        """Create an order and show the assignment and route map."""
        values = self.inputs.parse_order_coordinates(args)
        res = (values[0], values[1])
        cus = (values[2], values[3])
        result = self.orders.create_order(res, cus)
        order = result["order"]
        rider = result["rider"]
        self.out(f"Order #{order.id} created.")
        self.out(f"Restaurant: input {res} -> grid cell {grid_cell(res)} "
                 f"(centre {order.res_pos})")
        self.out(f"Customer:   input {cus} -> grid cell {grid_cell(cus)} "
                 f"(centre {order.cus_pos})")
        if result["new_riders"]:
            ids = ", ".join(f"#{r.rider_id}" for r in result["new_riders"])
            self.out(f"New rider added: yes (Rider {ids})")
        else:
            self.out("New rider added: no")
        if rider is None:
            self.out("No rider available: order is queued until a rider is "
                     f"recruited (funds {SystemManager.get_funds()}, "
                     f"threshold {system.get_param('recruit_threshold')}).")
            return
        self.out(f"Assigned to Rider #{rider.rider_id} | speed "
                 f"{rider.speed} units/tick | distance {result['distance']} "
                 f"units | ETA {result['eta_ticks']} ticks")
        self.out("Route map (rider -> restaurant -> customer):")
        self.out(self.display.render_map(route=result["route"]))

    def _cmd_status(self, args: List[str]) -> None:
        """Show the system status snapshot."""
        self.out(self.display.status_text())

    def _cmd_orders(self, args: List[str]) -> None:
        """Show the table of all orders."""
        self.out(self.display.orders_text(self.orders.all_orders()))

    def _cmd_riders(self, args: List[str]) -> None:
        """Show the status-change log for every rider."""
        self.out(self.display.riders_text(SystemManager.get_riders()))

    def _cmd_map(self, args: List[str]) -> None:
        """Show the ASCII city map."""
        self.out(self.display.render_map())

    def _cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by ``n`` extra ticks."""
        count = 1
        if args:
            count = self.inputs.parse_integer(args[0], "tick count")
            if not 1 <= count <= 1000:
                raise ValueError("tick count must be between 1 and 1000.")
        for _ in range(count):
            self.simulate_tick()
        self.out(f"Advanced {count} tick(s). Current tick: "
                 f"{SystemManager.current_tick()}")

    def _cmd_history(self, args: List[str]) -> None:
        """Print the numbered command history."""
        if not self.inputs.history:
            self.out("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            self.out(f"{index:>4}  {entry}")

    def _cmd_save(self, args: List[str]) -> None:
        """Save the current state to a JSON file."""
        path = args[0] if args else self.state_path
        persistence.save_state(path)
        self.out(f"State saved to {path}")

    def _cmd_help(self, args: List[str]) -> None:
        """Show the help text."""
        self.out(HELP_TEXT)

    def _cmd_quit(self, args: List[str]) -> None:
        """Stop the simulation loop."""
        SystemManager.stop()
        self.out("Goodbye.")


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator")
    parser.add_argument("--config", default="config.json",
                        help="JSON file with system parameter overrides")
    parser.add_argument("--state", default="data/state.json",
                        help="default file for the 'save' command")
    parser.add_argument("--log-file", default=None,
                        help="optional file for log output")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging on stderr")
    return parser.parse_args(argv)


def setup_logging(debug: bool, log_file: Optional[str]) -> None:
    """Configure console and optional file logging."""
    level = logging.DEBUG if debug else logging.WARNING
    handlers: List[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_file:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    setup_logging(args.debug, args.log_file)
    try:
        import readline  # noqa: F401  (enables arrow-key history when present)
    except ImportError:
        pass

    system.init_system()
    overrides = persistence.apply_config(args.config)
    if overrides:
        print(f"Loaded {overrides} parameter override(s) from {args.config}")

    app = Application(args.state)
    return app.run()


if __name__ == "__main__":
    sys.exit(main())
