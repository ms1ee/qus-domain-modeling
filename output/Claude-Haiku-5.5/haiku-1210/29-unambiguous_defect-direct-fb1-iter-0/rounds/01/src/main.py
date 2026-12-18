"""Entry point: command-line food delivery dispatch simulator.

Run from the ``src`` directory::

    python main.py [--config config.json] [--save [PATH]] [--debug]
"""

import argparse
import logging
import os
import sys

import globalvar
from constants import DEFAULT_CONFIG_FILE, DEFAULT_STATE_FILE, STATE_IDLE
from display import DisplayManager
from input_manager import InputError, InputManager
from order import OrderManager
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")


class DispatchApp:
    """Interactive command loop tying all modules together."""

    def __init__(self, config_path=None, save_path=None, input_manager=None):
        """Create the application.

        Args:
            config_path: Optional JSON configuration file.
            save_path: Optional path to save state on exit.
            input_manager: Optional injected ``InputManager``.
        """
        self.system = SystemManager()
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.input = input_manager or InputManager()
        self.save_path = save_path
        self.config_path = config_path
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
        }

    @staticmethod
    def output(text=""):
        """Print text to the console."""
        print(text)

    def run(self):
        """Run the main loop until the running flag is cleared."""
        self.output("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        try:
            while self.system.is_running():
                try:
                    line = self.input.read_command("dispatch> ")
                except EOFError:
                    self.output()
                    break
                except KeyboardInterrupt:
                    self.output()
                    break
                if not line:
                    continue
                self.dispatch(line)
        finally:
            self._save_on_exit()

    def _save_on_exit(self):
        """Save state when a save path was requested."""
        if not self.save_path:
            return
        try:
            self.system.save_state(self.save_path)
            self.output(f"State saved to {self.save_path}")
        except OSError as exc:
            self.output(f"Could not save state: {exc}")

    def dispatch(self, line):
        """Parse and execute a single command line.

        Args:
            line: Raw command text.
        """
        command, args = self.input.parse_line(line)
        if command is None:
            self.output(f"Unknown command: '{line.split()[0]}'. Type 'help'.")
            return
        try:
            self._handlers[command](args)
        except InputError as exc:
            self.output(f"Input error: {exc}")
        except Exception:
            logger.exception("Command '%s' failed", command)
            self.output("An internal error occurred; riders were repaired. "
                        "See log for details.")
            self.system.repair()

    def cmd_start(self, args):
        """Create an order, assign a rider and show the route map."""
        if args:
            coords = self.input.parse_coordinates(args)
        else:
            coords = self.input.prompt_coordinates()
            if coords is None:
                self.output("Order cancelled.")
                return

        try:
            order = self.orders.create_order(coords)
        except ValueError as exc:
            raise InputError(str(exc)) from None

        try:
            rider, new_added = self.orders.assign_order(order)
        except RuntimeError as exc:
            self.orders.discard_order(order)
            self.output(f"Order could not be assigned: {exc}")
            return

        route = self.orders.route_for(rider, order)
        ticks = self.orders.estimate_ticks(rider, order)
        riders = globalvar.get_value("riders", [])
        self.output(f"Order {order.id} created.")
        self.output(f"Restaurant grid position: {order.res_pos}")
        self.output(f"Customer grid position:   {order.cus_pos}")
        if new_added:
            self.output(f"A new rider was added: Rider {rider.rider_id} "
                        f"(cost {globalvar.get_setting('recruit_cost')}).")
        else:
            self.output("No new rider was added.")
        self.output(f"Assigned to Rider {rider.rider_id} "
                    f"(speed {rider.speed} units/tick, estimated "
                    f"{ticks} ticks, route distance "
                    f"{order.distance} + pickup leg).")
        self.output(self.display.render_map(riders, globalvar.get_value("orders"),
                                            route))

    def cmd_status(self, _args):
        """Show funds and rider snapshot."""
        riders = globalvar.get_value("riders", [])
        issues = self.system.check_consistency()
        self.output(self.display.format_status(self.system.get_funds(),
                                               riders, issues))

    def cmd_orders(self, _args):
        """List all orders."""
        self.output(self.display.format_orders(self.orders.all_orders()))

    def cmd_riders(self, _args):
        """List every rider status-change record."""
        self.output(self.display.format_rider_log(
            globalvar.get_value("riders", [])))

    def cmd_map(self, _args):
        """Render the current map."""
        self.output(self.display.render_map())

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks."""
        steps = 1
        if args:
            try:
                steps = int(args[0])
            except ValueError:
                raise InputError(f"tick count must be an integer, got "
                                 f"'{args[0]}'") from None
            if not 1 <= steps <= 1000:
                raise InputError("tick count must be between 1 and 1000")
        now = self.system.tick(steps)
        riders = globalvar.get_value("riders", [])
        busy = sum(1 for r in riders if r.state != STATE_IDLE)
        completed = len(self.orders.completed_orders())
        self.output(f"Simulated {steps} tick(s). Current tick: {now}. "
                    f"Busy riders: {busy}/{len(riders)}. "
                    f"Completed orders: {completed}.")

    def cmd_history(self, _args):
        """Show command history."""
        if not self.input.history:
            self.output("No commands yet.")
            return
        for index, entry in enumerate(self.input.history, start=1):
            self.output(f"{index:>4}  {entry}")

    def cmd_help(self, _args):
        """Show help text."""
        self.output(self.display.format_help())

    def cmd_quit(self, _args):
        """Stop the main loop."""
        self.system.stop()
        self.output("Goodbye.")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Process exit code.
    """
    parser = argparse.ArgumentParser(
        description="Food delivery order dispatch simulator.")
    parser.add_argument("--config", default=None,
                        help=f"JSON configuration file "
                             f"(default: {DEFAULT_CONFIG_FILE} if present)")
    parser.add_argument("--save", nargs="?", const=DEFAULT_STATE_FILE,
                        default=None,
                        help="save state JSON on exit (optional path)")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        stream=sys.stderr,
    )

    init_system()
    config_path = args.config
    if config_path is None and os.path.exists(DEFAULT_CONFIG_FILE):
        config_path = DEFAULT_CONFIG_FILE
    try:
        SystemManager().load_config(config_path)
    except (OSError, ValueError) as exc:
        logger.warning("Ignoring configuration %s: %s", config_path, exc)

    app = DispatchApp(config_path=config_path, save_path=args.save)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
