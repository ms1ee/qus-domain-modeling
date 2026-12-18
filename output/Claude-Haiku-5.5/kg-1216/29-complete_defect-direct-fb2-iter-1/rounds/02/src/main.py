"""Command-line entry point for the food delivery dispatch simulator.

Run with:  python src/main.py [--config FILE] [--save FILE] [--debug]

Every command advances the simulation by one tick (except quit and tick,
which control time explicitly). 'tick N' advances N ticks at once.
"""

import argparse
import logging
import sys
from typing import List, Optional

import globalvar
from display_manager import DisplayManager
from input_manager import CommandError, InputManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

DEFAULT_SAVE_PATH = "dispatch_state.json"

HELP_TEXT = """\
Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Place an order: restaurant then customer x/y
                            (0-800). Prompts if coordinates are omitted.
  status               (st) Funds, riders, and each rider's state/orders.
  orders               (o)  Details of all orders.
  riders               (r)  Status-change log for every rider.
  map                  (m)  ASCII map of riders, restaurants, customers.
  tick [N]             (t)  Advance the simulation N ticks (default 1).
  save [FILE]          (sv) Save state to JSON (default dispatch_state.json).
  history              (hi) Show recent commands.
  help                 (h)  Show this help.
  quit / exit          (q)  Leave the program.
Each command advances the simulation by one tick, except 'tick' which
advances by its own count.
"""


class DispatchCLI:
    """Interactive command loop tying the subsystems together."""

    def __init__(self, config_path: Optional[str] = None,
                 save_path: str = DEFAULT_SAVE_PATH) -> None:
        """Initialize all subsystems.

        Args:
            config_path: Optional JSON configuration file.
            save_path: Default destination for the 'save' command.
        """
        self.system: SystemManager = init_system(config_path)
        self.inputs = InputManager()
        self.display = DisplayManager()
        self.save_path = save_path
        self.handlers = {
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
            "exit": self.cmd_quit,
        }

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self) -> None:
        """Run the interactive loop until quit or end of input."""
        print("Food Delivery Dispatch Simulator (8x8 grid, 800x800 units)")
        print("Type 'help' for commands.")
        while globalvar.get_value("running"):
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not line:
                continue
            self.inputs.record(line)
            self.execute(line)
        print("Simulation ended.")

    def execute(self, line: str) -> None:
        """Parse and run one command, recovering from failures.

        Args:
            line: Raw command line.
        """
        try:
            command, args = self.inputs.parse(line)
            self.handlers[command](args)
            if command not in ("quit", "exit", "tick"):
                if globalvar.get_value("running"):
                    self.system.tick()
        except CommandError as exc:
            print(f"Error: {exc}")
        except EOFError:
            raise
        except Exception as exc:  # noqa: BLE001 - keep the CLI alive
            logger.exception("Unexpected failure while running '%s'", line)
            print(f"Unexpected error: {exc}. Attempting recovery...")
            repairs = self.system.check_consistency()
            print(f"Recovery complete ({repairs} rider state(s) repaired).")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def cmd_start(self, args: List[str]) -> None:
        """Place an order and show the assignment route map."""
        if not args:
            print("Enter: restaurant_x restaurant_y customer_x customer_y")
            args = self.inputs.read_line("coords> ").split()
        values = self.inputs.parse_coordinates(args)
        res_input = (values[0], values[1])
        cus_input = (values[2], values[3])
        result = self.system.place_order(res_input, cus_input)
        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]

        print(f"Order #{order.id} created at tick {order.start_tick}")
        print(f"  Restaurant: input {res_input} -> grid center "
              f"{order.res_pos}")
        print(f"  Customer:   input {cus_input} -> grid center "
              f"{order.cus_pos}")
        if new_rider is not None:
            print(f"New rider R{new_rider.rider_id} recruited "
                  f"(funds now {self.system.funds})")
        if rider is None:
            print("No rider available. Order queued as pending; it will be "
                  "assigned when a rider can take it.")
        else:
            print(self.display.render_assignment(
                rider, order, self.system.riders))

    def cmd_status(self, _args: List[str]) -> None:
        """Print the system snapshot."""
        print(self.display.render_status(self.system.snapshot()))

    def cmd_orders(self, _args: List[str]) -> None:
        """Print all order details."""
        print(self.display.render_orders(
            self.system.order_manager.all_orders()))

    def cmd_riders(self, _args: List[str]) -> None:
        """Print every rider's status-change log."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, _args: List[str]) -> None:
        """Print the ASCII map of the current state."""
        print(self.display.render_map(
            self.system.riders, self.system.order_manager.all_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulation by N ticks."""
        count = self.inputs.parse_count(args, default=1)
        self.system.run_ticks(count)
        print(f"Advanced {count} tick(s); now at tick {self.system.tick_count}")

    def cmd_save(self, args: List[str]) -> None:
        """Save the state to a JSON file."""
        path = args[0] if args else self.save_path
        if self.system.save_state(path):
            print(f"State saved to {path}")
        else:
            print(f"Error: could not write {path}")

    def cmd_history(self, _args: List[str]) -> None:
        """Print recent commands."""
        if not self.inputs.history:
            print("No commands yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, _args: List[str]) -> None:
        """Print command help."""
        print(HELP_TEXT)

    def cmd_quit(self, _args: List[str]) -> None:
        """Stop the main loop."""
        globalvar.set_value("running", False)


def configure_logging(debug: bool, log_file: Optional[str]) -> None:
    """Configure application logging.

    Args:
        debug: Enable DEBUG level output on stderr.
        log_file: Optional file to receive log output.
    """
    level = logging.DEBUG if debug else logging.WARNING
    handlers: List[logging.Handler] = [logging.StreamHandler(sys.stderr)]
    if log_file:
        try:
            handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
        except OSError as exc:
            print(f"Warning: cannot open log file {log_file}: {exc}",
                  file=sys.stderr)
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=handlers,
    )


def parse_args(argv: Optional[List[str]] = None) -> argparse.Namespace:
    """Parse command-line options.

    Args:
        argv: Argument list (defaults to sys.argv[1:]).

    Returns:
        Parsed namespace.
    """
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument("--save", default=DEFAULT_SAVE_PATH,
                        help="default file for the save command")
    parser.add_argument("--log-file", help="write log output to this file")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging")
    return parser.parse_args(argv)


def main(argv: Optional[List[str]] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    configure_logging(args.debug, args.log_file)
    try:
        cli = DispatchCLI(config_path=args.config, save_path=args.save)
        cli.run()
    except Exception:  # noqa: BLE001 - top-level safety net
        logger.exception("Fatal error")
        print("Fatal error. See log for details.", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
