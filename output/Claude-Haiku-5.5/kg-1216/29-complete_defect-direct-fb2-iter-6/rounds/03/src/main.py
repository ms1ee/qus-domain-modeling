"""Command-line entry point for the food delivery dispatch simulator.

Usage:
    python src/main.py [config.json]

Commands (shortcuts in brackets):
    start [rx ry cx cy]  [a]  Create an order, dispatch it and simulate delivery
    status               [s]  Funds, riders and active orders
    orders               [o]  Details for all orders
    riders               [r]  Status change log for all riders
    map                  [m]  ASCII city map
    tick [n]             [t]  Advance the simulation by n ticks (default 1)
    save [file]          [w]  Save state as JSON
    history              [hist]  Show command history
    help                 [h]  Show help
    quit                 [q, x, exit]  Exit
"""

import logging
import os
import sys
from typing import Dict, List

import grid
from display import DisplayManager
from input_manager import COORDINATE_LABELS, InputManager
from order_model import ORDER_COMPLETED, ORDER_PENDING
from system import SystemManager, init_system

DEFAULT_CONFIG_PATH = "config.json"
DEFAULT_STATE_PATH = "dispatch_state.json"
LOG_PATH = "dispatch.log"
MAX_TICK_COMMAND = 10000

BANNER = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Map is 800x800 with 8x8 grid cells."
)

HELP_TEXT = """Commands:
  start [rx ry cx cy]  (a)     Create an order: restaurant then customer (0-800).
                               Without arguments you are prompted for each value.
  status               (s)     System funds, riders and active orders.
  orders               (o)     Details of all orders.
  riders               (r)     Status-change log of all riders.
  map                  (m)     ASCII map of riders and order locations.
  tick [n]             (t)     Advance simulated time by n ticks (default 1).
  save [file]          (w)     Save configuration, riders and orders as JSON.
  history              (hist)  Show commands entered in this session.
  help                 (h, ?)  Show this help.
  quit                 (q, x, exit)  Exit the program."""

logger = logging.getLogger("dispatch")


def setup_logging(log_path: str = LOG_PATH) -> None:
    """Configure file logging; console output is reserved for the user."""
    try:
        logging.basicConfig(
            filename=log_path,
            level=logging.INFO,
            format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        )
    except OSError:  # pragma: no cover - unwritable working directory
        logging.basicConfig(level=logging.WARNING)


class DispatchShell:
    """Interactive command loop binding user commands to the system."""

    def __init__(self, system: SystemManager, inputs: InputManager,
                 display: DisplayManager) -> None:
        """Create the shell.

        Args:
            system: The initialised system manager.
            inputs: Input manager for parsing and prompts.
            display: Display manager for rendering output.
        """
        self.system = system
        self.inputs = inputs
        self.display = display
        self.handlers: Dict[str, object] = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "help": self.cmd_help,
            "history": self.cmd_history,
            "quit": self.cmd_quit,
        }

    def run(self) -> None:
        """Run the main command loop until the user quits."""
        print(BANNER)
        while self.system.running:
            try:
                line = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break

            command, args = self.inputs.parse_command(line)
            if command == "":
                continue
            self.inputs.record(line)

            try:
                self.dispatch(command, args)
            except EOFError:
                break
            except KeyboardInterrupt:
                print()
                break
            except ValueError as exc:
                print(f"Input error: {exc}")
            except Exception as exc:  # error recovery keeps the loop alive
                logger.exception("Command %r failed", command)
                print(f"Internal error ({exc.__class__.__name__}); verifying system state.")
                self._verify_state()
            self._verify_state()

        self.system.stop()
        print("Goodbye.")

    def dispatch(self, command: str, args: List[str]) -> None:
        """Route a canonical command to its handler."""
        handler = self.handlers.get(command)
        if handler is None:
            print(f"Unknown command '{args[0] if args else command}'. Type 'help'.")
            return
        handler(args)

    def _verify_state(self) -> None:
        """Run consistency checks and report any automatic repairs."""
        try:
            for issue in self.system.check_consistency():
                print(f"[recovered] {issue}")
        except Exception:  # pragma: no cover - defensive
            logger.exception("Consistency check failed")

    # ---------------------------------------------------------- commands
    def cmd_start(self, args: List[str]) -> None:
        """Create an order, dispatch it and simulate until it is delivered."""
        if args and len(args) != 4:
            raise ValueError(
                "start expects four integers: restaurant_x restaurant_y customer_x customer_y"
            )
        if args:
            values = [
                self.inputs.parse_coordinate(token, label)
                for token, label in zip(args, COORDINATE_LABELS)
            ]
        else:
            collected = self.inputs.prompt_coordinates()
            if collected is None:
                print("Order cancelled.")
                return
            values = collected

        restaurant = (values[0], values[1])
        customer = (values[2], values[3])
        order, new_rider = self.system.submit_order(restaurant, customer)

        print(f"Order #{order.id} created at tick {order.start_tick}.")
        print(f"  Restaurant: input {restaurant} -> grid centre {order.restaurant}")
        print(f"  Customer:   input {customer} -> grid centre {order.customer}")
        print(f"  New rider added: {'yes' if new_rider else 'no'}")

        if order.status == ORDER_PENDING:
            print("No rider is available (funds below recruitment threshold); order is queued.")
            return

        rider = self.system.get_rider(order.rider_id)
        if rider is None:
            print("Assigned rider could not be found; the order has been queued for repair.")
            return
        start_index = max(len(rider.route_history) - 1, 0)
        print(f"  Assigned to rider #{rider.rider_id} (speed {rider.speed} units/tick).")

        ticks = self.system.run_until_order_completed(order)
        if order.status == ORDER_COMPLETED:
            route = rider.route_history[start_index:]
            print(self.display.render_route_map(
                route, order, rider.rider_id, rider.speed, order.time_taken or ticks))
            efficiency = "-" if order.efficiency is None else f"{order.efficiency:.2f}"
            print(f"Delivered in {order.time_taken} ticks; distance {order.distance}; "
                  f"efficiency {efficiency} units/tick.")
        else:
            print(f"Order not delivered after {ticks} ticks; use 'status' to monitor it.")

    def cmd_status(self, args: List[str]) -> None:
        """Print a snapshot of the simulation state."""
        print(self.display.render_status(
            self.system.funds, self.system.riders, self.system.active_orders()))

    def cmd_orders(self, args: List[str]) -> None:
        """Print details for all orders."""
        print(self.display.render_orders(self.system.orders))

    def cmd_riders(self, args: List[str]) -> None:
        """Print the status-change log for every rider."""
        print(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, args: List[str]) -> None:
        """Print the ASCII city map."""
        print(self.display.render_map(self.system.riders, self.system.active_orders()))

    def cmd_tick(self, args: List[str]) -> None:
        """Advance the simulated clock by the requested number of ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"tick count must be an integer, got {args[0]!r}") from None
        if not 1 <= count <= MAX_TICK_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICK_COMMAND}")
        for _ in range(count):
            self.system.tick()
        print(f"Advanced {count} tick(s); current tick {self.system.current_tick}.")

    def cmd_save(self, args: List[str]) -> None:
        """Save the current state to a JSON file."""
        path = args[0] if args else DEFAULT_STATE_PATH
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"could not write {path}: {exc.strerror or exc}") from None
        print(f"State saved to {os.path.abspath(path)}.")

    def cmd_help(self, args: List[str]) -> None:
        """Print the command reference."""
        print(HELP_TEXT)

    def cmd_history(self, args: List[str]) -> None:
        """Print the commands entered in this session."""
        if not self.inputs.history:
            print("No commands yet.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_quit(self, args: List[str]) -> None:
        """Stop the main loop."""
        self.system.stop()


def main(argv: List[str] = None) -> int:
    """Program entry point.

    Args:
        argv: Optional argument list; ``argv[1]`` may name a configuration file.

    Returns:
        Process exit code.
    """
    arguments = list(sys.argv if argv is None else argv)
    setup_logging()
    config_path = arguments[1] if len(arguments) > 1 else DEFAULT_CONFIG_PATH
    system = init_system(config_path if os.path.exists(config_path) else None)
    shell = DispatchShell(system, InputManager(), DisplayManager())
    shell.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
