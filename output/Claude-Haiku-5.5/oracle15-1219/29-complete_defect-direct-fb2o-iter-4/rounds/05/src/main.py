"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with:  python src/main.py [--config config.json] [--log-file app.log]
"""

import argparse
import logging
import sys

import globalvar
from config import load_config, save_json
from display import DisplayManager
from input_manager import InputError, InputManager
from system import init_system

logger = logging.getLogger("dispatch")

BANNER = (
    "Food Delivery Order Dispatch System\n"
    "Type 'help' for commands. Grid: 8x8 cells, coordinates 0-800."
)

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  [n] Create an order (prompts if no coordinates given)
  status               [s] Funds, riders, and their states
  orders               [o] All order details
  riders               [r] Every rider status-change log entry
  map                  [m] ASCII map with riders and orders
  tick [n]             [t] Advance the simulation by n ticks (default 1)
  history              [hist] Show command history
  !! / !n                  Repeat last command / command number n
  help                 [h] Show this help
  quit / exit          [q] Exit the program"""


class App:
    """Runs the interactive command loop and dispatches commands."""

    def __init__(self, system, inputs=None, display=None):
        """Create the application.

        Args:
            system: SystemManager instance.
            inputs: InputManager instance (optional).
            display: DisplayManager instance (optional).
        """
        self.system = system
        self.inputs = inputs or InputManager()
        self.display = display or DisplayManager()
        self.handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the main loop until quit, end of input, or interrupt."""
        print(BANNER)
        while globalvar.get_value("running", True):
            try:
                line = self.inputs.read_line("> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            except InputError as exc:
                print(f"Error: {exc}")
                continue
            if not line:
                continue
            try:
                command, args = self.inputs.parse(line)
                self.handlers[command](args)
            except InputError as exc:
                print(f"Error: {exc}")
            except Exception:  # error recovery: keep the session alive
                logger.exception("Command failed: %s", line)
                print("Unexpected error while processing the command. "
                      "System state has been preserved; see log for details.")
                self.system.check_consistency()

    def cmd_start(self, args):
        """Create an order and assign the best rider."""
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            print(f"Enter restaurant and customer coordinates (0-800).")
            coords = self.inputs.prompt_coordinates()

        result = self.system.submit_order(coords)
        order = result["order"]
        rx, ry = order.res_pos
        cx, cy = order.cus_pos

        print(f"Order #{order.id}")
        print(f"  Restaurant: input ({order.res_raw[0]}, {order.res_raw[1]}) "
              f"-> grid cell centre ({rx}, {ry})")
        print(f"  Customer:   input ({order.cus_raw[0]}, {order.cus_raw[1]}) "
              f"-> grid cell centre ({cx}, {cy})")

        if result["new_rider"] is not None:
            print(f"  New rider added: #{result['new_rider'].rider_id} "
                  f"(funds now {self.system.funds})")
        else:
            print("  No new rider added.")

        rider = result["rider"]
        if rider is None:
            print(f"  Order rejected: no rider available "
                  f"(funds {self.system.funds}, hiring needs "
                  f"{self.system.config['hire_threshold']}).")
            return

        print(f"  Assigned to rider #{rider.rider_id} "
              f"(state: {rider.state}, queued orders: {len(rider.orders) - 1})")
        print(self.display.format_route_summary(
            result["route"], rider.speed, result["eta_ticks"]))
        print(self.display.render_map(self.system.riders,
                                      self.system.order_manager.active,
                                      result["route"]))

    def cmd_status(self, _args):
        """Show funds and rider states."""
        print(self.display.format_status(self.system.status_snapshot()))

    def cmd_orders(self, _args):
        """Show all orders."""
        print(self.display.format_orders(self.system.order_manager.orders))

    def cmd_riders(self, _args):
        """Show the event log for every rider."""
        print(self.display.format_riders(self.system.riders))

    def cmd_map(self, _args):
        """Show the ASCII map."""
        print(self.display.render_map(self.system.riders,
                                      self.system.order_manager.active))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise InputError(f"'{args[0]}' is not an integer tick count") from None
            if not 1 <= steps <= 1000:
                raise InputError("tick count must be between 1 and 1000")
        completed = self.system.tick(steps)
        print(f"Advanced {steps} tick(s). Current tick: {self.system.tick}")
        for order in completed:
            print(f"  Order #{order.id} delivered by rider #{order.rider_id} "
                  f"in {order.time_taken} ticks (distance {order.distance}); "
                  f"fee earned.")
        print(f"Funds: {self.system.funds}")

    def cmd_history(self, _args):
        """Show the most recent commands."""
        history = self.inputs.history[-20:]
        if not history:
            print("No commands yet.")
            return
        start = len(self.inputs.history) - len(history) + 1
        for offset, line in enumerate(history):
            print(f"  {start + offset:>3}  {line}")

    def cmd_help(self, _args):
        """Show the command list."""
        print(HELP_TEXT)

    def cmd_quit(self, _args):
        """Save state if configured and exit the main loop."""
        state_file = self.system.config.get("state_file")
        if state_file:
            save_json(state_file, self.system.export_state())
            print(f"State saved to {state_file}")
        self.system.stop()
        print("Goodbye.")


def _setup_logging(log_file):
    """Configure logging: to a file if given, otherwise silent."""
    root = logging.getLogger()
    root.setLevel(logging.DEBUG)
    if log_file:
        handler = logging.FileHandler(log_file, encoding="utf-8")
        handler.setFormatter(logging.Formatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s"))
        root.addHandler(handler)
    else:
        root.addHandler(logging.NullHandler())


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        int: Process exit code.
    """
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", help="path to a JSON configuration file")
    parser.add_argument("--log-file", help="write debug logs to this file")
    args = parser.parse_args(argv)

    _setup_logging(args.log_file)
    try:
        cfg = load_config(args.config)
    except (OSError, ValueError) as exc:
        print(f"Warning: could not load configuration ({exc}); using defaults.")
        cfg = load_config(None)

    system = init_system()
    logger.info("Simulator started with config %s", cfg)
    App(system).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
