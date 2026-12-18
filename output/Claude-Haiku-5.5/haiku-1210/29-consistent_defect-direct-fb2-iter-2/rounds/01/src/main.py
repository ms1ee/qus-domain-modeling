"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Main loop: each iteration is one unit of simulated time (a tick). The user
command entered in the iteration is executed, and then the simulation
advances by one tick.
"""

import logging
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import globalvar  # noqa: E402
from display import DisplayManager  # noqa: E402
from input_manager import InputManager  # noqa: E402
from order import OrderManager  # noqa: E402
from system import SystemManager, init_system, load_config  # noqa: E402

CONFIG_FILE = "dispatch_config.json"
STATE_FILE = "dispatch_state.json"
LOG_FILE = "dispatch.log"

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Submit an order (restaurant then customer, 0-1000)
  status (st)          Show funds, riders and their status
  orders (o)           Show all orders
  riders (r)           Show every rider status-change record
  map (m)              Show the ASCII map with riders and orders
  tick [n] (t)         Advance the simulation n extra ticks
  save (v)             Save the system state to dispatch_state.json
  history              Show command history
  !!                   Repeat the previous command
  help (h, ?)          Show this help
  quit (q) / exit (x)  Leave the program
"""


class DispatchApp:
    """Interactive application combining all managers.

    Args:
        system: The SystemManager instance.
        orders: The OrderManager instance.
        display: The DisplayManager instance.
        inp: The InputManager instance.
    """

    def __init__(self, system: SystemManager, orders: OrderManager,
                 display: DisplayManager, inp: InputManager):
        self.system = system
        self.orders = orders
        self.display = display
        self.inp = inp

    def run(self) -> None:
        """Run the main loop until the system stops or input ends."""
        print("Food Delivery Order Dispatch System. Type 'help' for commands.")
        while self.system.running:
            try:
                line = self.inp.read_line()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            try:
                command, args = self.inp.parse(line)
                if command:
                    self.execute(command, args)
            except ValueError as exc:
                print(f"Error: {exc}")
            except Exception as exc:  # Error recovery: keep running.
                logger.exception("Unexpected error handling command")
                print(f"Internal error: {exc}. System state preserved.")
            if self.system.running:
                self.system.tick()
        print("Goodbye.")

    def execute(self, command: str, args: list) -> None:
        """Dispatch a parsed command to its handler."""
        handlers = {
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
        handlers[command](args)

    def cmd_start(self, args: list) -> None:
        """Handle 'start': input an order and show the assignment route."""
        if not args:
            text = self.inp.read_text(
                "Enter restaurant_x restaurant_y customer_x customer_y: ")
            args = text.split()
        coords = self.inp.parse_coordinates(args)
        result = self.orders.submit(coords)
        print(self.display.format_route(
            result, self.system.riders, [result["order"]]))

    def cmd_status(self, args: list) -> None:
        """Handle 'status': snapshot of funds and riders."""
        text = self.display.format_status(
            self.system.funds, self.system.current_tick(),
            self.system.riders, self.system.check_consistency())
        print(text)

    def cmd_orders(self, args: list) -> None:
        """Handle 'orders': table of all orders."""
        print(self.display.format_orders(OrderManager.all_orders()))

    def cmd_riders(self, args: list) -> None:
        """Handle 'riders': every recorded status change."""
        print(self.display.format_rider_log(self.system.riders))

    def cmd_map(self, args: list) -> None:
        """Handle 'map': ASCII map with riders and active orders."""
        active = [o for o in OrderManager.all_orders()
                  if o.status != "completed"]
        print(self.display.render_map(self.system.riders, active))

    def cmd_tick(self, args: list) -> None:
        """Handle 'tick [n]': advance the simulation n extra ticks."""
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise ValueError("tick count must be an integer") from exc
            if count < 0 or count > 100000:
                raise ValueError("tick count must be between 0 and 100000")
        for _ in range(count):
            self.system.tick()
        print(f"Simulated time: tick {self.system.current_tick()}")

    def cmd_save(self, args: list) -> None:
        """Handle 'save': persist the system state to a JSON file."""
        self.system.save_state(STATE_FILE)
        print(f"State saved to {STATE_FILE}")

    def cmd_history(self, args: list) -> None:
        """Handle 'history': list previously entered commands."""
        if not self.inp.history:
            print("No history yet.")
            return
        for index, entry in enumerate(self.inp.history, start=1):
            print(f"{index:>4}  {entry}")

    def cmd_help(self, args: list) -> None:
        """Handle 'help': print the command list."""
        print(HELP_TEXT)

    def cmd_quit(self, args: list) -> None:
        """Handle 'quit' and 'exit': stop the main loop."""
        self.system.stop()


def _setup_logging(debug: bool) -> None:
    """Configure file logging and optional console debugging output."""
    level = logging.DEBUG if debug else logging.INFO
    root = logging.getLogger("dispatch")
    root.setLevel(level)
    try:
        handler = logging.FileHandler(LOG_FILE, encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
    except OSError:  # pragma: no cover - read-only directories
        pass
    if debug:
        console = logging.StreamHandler(sys.stderr)
        console.setFormatter(logging.Formatter("DEBUG %(name)s: %(message)s"))
        root.addHandler(console)


def main(argv=None) -> int:
    """Program entry point.

    Args:
        argv: Optional list of command-line arguments (``--debug`` enables
            verbose logging to stderr).

    Returns:
        Process exit code.
    """
    argv = list(sys.argv[1:] if argv is None else argv)
    _setup_logging("--debug" in argv)
    config = load_config(CONFIG_FILE)
    system = init_system(config)
    app = DispatchApp(system, OrderManager(system), DisplayManager(),
                      InputManager())
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
