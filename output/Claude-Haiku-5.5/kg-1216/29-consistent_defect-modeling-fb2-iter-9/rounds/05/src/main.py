"""Command-line entry point of the food delivery dispatch simulator.

Usage:
    python src/main.py [--config config.json] [--debug]

Type 'help' at the prompt for the list of commands.
"""

import argparse
import logging
import sys

from config import apply_config, load_config
from display import DisplayManager
from input_manager import InputManager
from system import init_system

logger = logging.getLogger("dispatch")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s) Submit an order. Restaurant then customer
                           coordinates (0-1000). Prompts if omitted.
  status               (st) Funds, riders, their positions and orders.
  orders               (o) Details of all orders.
  riders               (r) Event log of every rider status change.
  map                  (m) ASCII map with riders and active orders.
  step [n]             (n) Advance the simulation by n ticks (default 1).
  check                (c) Verify and repair system state consistency.
  save [path]          (w) Save a JSON snapshot of the system.
  history              (hist) Show command history.
  !!                       Repeat the last command.
  help                 (h, ?) Show this help.
  quit / exit          (q, e) Leave the simulator.
"""


class DispatchApp:
    """Interactive application wiring the system, display and input layers.

    Attributes:
        config: The loaded configuration dictionary.
        system: The ``SystemManager`` instance.
        display: The ``DisplayManager`` instance.
        inputs: The ``InputManager`` instance.
    """

    def __init__(self, config_path=None, input_func=input, output=print):
        """Create the application and initialise the system.

        Args:
            config_path: Optional JSON configuration file path.
            input_func: Callable used to read user input.
            output: Callable used to print messages.
        """
        self.config = load_config(config_path)
        self.system = init_system()
        apply_config(self.config)
        self.display = DisplayManager(self.system)
        self.inputs = InputManager()
        self.input_func = input_func
        self.output = output
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "step": self.cmd_step,
            "check": self.cmd_check,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the main command loop until quit or end of input.

        Returns:
            Process exit code (0 on normal exit).
        """
        self.output("Food delivery dispatch simulator. "
                    "Type 'help' for commands.")
        while self.system.is_running:
            try:
                line = self.inputs.read_command(self.input_func)
            except (EOFError, KeyboardInterrupt):
                self.output("")
                break
            except ValueError as exc:
                self.output(f"Error: {exc}")
                continue
            if not line:
                continue
            try:
                self.dispatch(line)
            except ValueError as exc:
                self.output(f"Error: {exc}")
            except Exception:  # noqa: BLE001 - keep the session alive
                logger.exception("unexpected failure handling '%s'", line)
                self.output("Unexpected internal error; state preserved.")
        return 0

    def dispatch(self, line):
        """Parse and execute one command line.

        Args:
            line: The raw command line.
        """
        command, args = self.inputs.parse(line)
        if not command:
            return
        handler = self._handlers[command]
        handler(args)

    def cmd_start(self, args):
        """Create an order, assign a rider and show the route.

        Args:
            args: Four coordinate tokens, or an empty list to prompt.
        """
        tokens = args if args else self.inputs.prompt_coordinates(
            self.input_func)
        rx, ry, cx, cy = InputManager.parse_coordinates(tokens)
        result = self.system.submit_order(rx, ry, cx, cy)
        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]

        self.output(f"Order #{order.id} created.")
        self.output(f"  Restaurant grid origin: {order.res_pos}")
        self.output(f"  Customer grid origin:   {order.cus_pos}")
        if new_rider is not None:
            self.output(f"  New rider recruited: #{new_rider.rider_id} "
                        f"(funds now {self.system.funds})")
        else:
            self.output("  New rider recruited: no")
        if rider is None:
            self.output("  No rider available; order is waiting in queue.")
            return

        self.output(f"  Assigned to rider #{rider.rider_id}")
        route = self.system.path_planner.plan_route(
            (rider.x, rider.y), order.res_pos, order.cus_pos)
        ticks = -(-route.total_distance // max(1, rider.speed))
        self.output(f"  Rider speed: {rider.speed} units/tick")
        self.output(f"  Route distance: {route.total_distance} units, "
                    f"estimated time: {ticks} ticks")
        self.output("  Route map:")
        self.output(self.display.render_route(
            route, rider, order.res_pos, order.cus_pos))

    def cmd_status(self, args):
        """Print the system status snapshot.

        Args:
            args: Ignored.
        """
        self.output(self.display.format_status())

    def cmd_orders(self, args):
        """Print the table of all orders.

        Args:
            args: Ignored.
        """
        self.output(self.display.format_orders())

    def cmd_riders(self, args):
        """Print every recorded rider status change.

        Args:
            args: Ignored.
        """
        self.output(self.display.format_rider_log())

    def cmd_map(self, args):
        """Print the ASCII map.

        Args:
            args: Ignored.
        """
        self.output(self.display.render_map())

    def cmd_step(self, args):
        """Advance the simulation by one or more ticks.

        Args:
            args: Optional tick count (1-1000).

        Raises:
            ValueError: If the count is not a valid integer in range.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError("step count must be an integer") from None
            if not 1 <= count <= 1000:
                raise ValueError("step count must be between 1 and 1000")
        completed = 0
        for _ in range(count):
            completed += self.system.step()
        self.output(f"Advanced {count} tick(s). Current tick: "
                    f"{self.system.tick}. Orders completed: {completed}.")

    def cmd_check(self, args):
        """Verify system consistency and report any repairs.

        Args:
            args: Ignored.
        """
        issues = self.system.check_consistency(repair=True)
        if not issues:
            self.output("System state is consistent.")
        else:
            self.output("Repaired inconsistencies:")
            for issue in issues:
                self.output(f"  - {issue}")

    def cmd_save(self, args):
        """Save a JSON snapshot of the system.

        Args:
            args: Optional destination path.
        """
        path = args[0] if args else self.config["state_file"]
        self.system.save_state(path)
        self.output(f"System state saved to {path}.")

    def cmd_history(self, args):
        """Print the command history.

        Args:
            args: Ignored.
        """
        history = self.inputs.command_history
        if not history:
            self.output("History is empty.")
            return
        for index, entry in enumerate(history, start=1):
            self.output(f"  {index:>3}  {entry}")

    def cmd_help(self, args):
        """Print the help text.

        Args:
            args: Ignored.
        """
        self.output(HELP_TEXT)

    def cmd_quit(self, args):
        """Stop the main loop.

        Args:
            args: Ignored.
        """
        self.system.stop()
        self.output("Goodbye.")


def run(argv=None, input_func=input, output=print):
    """Parse command-line arguments and run the application.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).
        input_func: Callable used to read user input.
        output: Callable used to print messages.

    Returns:
        The process exit code.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch "
                                     "simulator")
    parser.add_argument("--config", default=None,
                        help="path to a JSON configuration file")
    parser.add_argument("--debug", action="store_true",
                        help="enable debug logging to stderr")
    options = parser.parse_args(argv)

    level = logging.DEBUG if options.debug else logging.WARNING
    logging.basicConfig(level=level, stream=sys.stderr,
                        format="%(asctime)s %(levelname)s %(name)s: "
                               "%(message)s")
    app = DispatchApp(config_path=options.config, input_func=input_func,
                      output=output)
    return app.run()


def main():
    """Program entry point."""
    sys.exit(run())


if __name__ == "__main__":
    main()
