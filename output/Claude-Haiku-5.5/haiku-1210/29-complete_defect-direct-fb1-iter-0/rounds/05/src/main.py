"""Command-line entry point for the food delivery dispatch simulator."""

import argparse
import logging
import sys

import globalvar
from display import DisplayManager
from input_manager import InputManager
from path_planner import PathPlanner
from system import STATE_PATH, SystemManager

logger = logging.getLogger("dispatch")


class DispatchApp:
    """Interactive command loop tying together all subsystems."""

    def __init__(self, config_path=None, input_func=None):
        """Create the application.

        Args:
            config_path: Optional JSON configuration file path.
            input_func: Optional replacement for ``input`` (useful for scripting).
        """
        self.system = SystemManager(config_path)
        self.inp = InputManager(input_func)
        self.display = DisplayManager()
        self._commands = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "tick": self._cmd_tick,
            "drain": self._cmd_drain,
            "save": self._cmd_save,
            "load": self._cmd_load,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
            "exit": self._cmd_quit,
        }

    def run(self):
        """Run the main loop until the running flag is cleared or input ends."""
        print("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running():
            try:
                text = self.inp.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not text:
                continue
            try:
                self.execute(text)
            except Exception as exc:  # Graceful recovery: report and continue.
                logger.exception("Command failed: %s", text)
                print(f"Error: {exc}. Please check the input and try again.")
        self.system.shutdown()
        print("Goodbye.")

    def execute(self, text):
        """Parse and run one command line.

        Args:
            text: Raw command text.
        """
        command, args = self.inp.parse(text)
        if command is None:
            return
        handler = self._commands.get(command)
        if handler is None:
            print(f"Unknown command '{command}'. Type 'help' for the list of commands.")
            return
        handler(args)

    # ------------------------------------------------------------------ #
    # Command handlers
    # ------------------------------------------------------------------ #
    def _cmd_start(self, args):
        """Create an order and show the assignment and route map."""
        if args:
            coords = InputManager.parse_coordinates(" ".join(args))
        else:
            coords = self.inp.read_coordinates()
            if coords is None:
                print("Order entry cancelled.")
                return
        restaurant, customer = coords[0:2], coords[2:4]
        result = self.system.submit_order(restaurant, customer)
        order = result["order"]
        rider = result["rider"]
        new_rider = result["new_rider"]

        print(f"Restaurant grid point : {order.res_pos}")
        print(f"Customer grid point   : {order.cus_pos}")
        if new_rider is not None:
            print(f"New rider added       : yes (rider {new_rider.rider_id})")
        else:
            print("New rider added       : no")

        if rider is None:
            print(f"No rider available. Order {order.id} is pending.")
            return

        route = PathPlanner.plan_multi([rider.pos, order.res_pos, order.cus_pos])
        length = PathPlanner.path_length(rider.pos, route)
        eta = PathPlanner.estimate_ticks(length, rider.speed)
        queued = len(rider.orders) - 1
        note = f" (queued behind {queued} order(s))" if queued > 0 else ""
        print(f"Order {order.id} assigned to rider {rider.rider_id}{note}")
        print(f"Rider speed           : {rider.speed} units/tick")
        print(f"Route length          : {length} units")
        print(f"Estimated time        : {eta} ticks")
        print("Route map:")
        print(self.display.render_map(
            riders=[rider],
            restaurants=[order.res_pos],
            customers=[order.cus_pos],
            route=[rider.pos] + route,
        ))

    def _cmd_status(self, args):
        """Print the system snapshot."""
        print(self.display.format_status(
            self.system.funds,
            self.system.tick_count,
            self.system.riders,
            len(self.system.order_manager.pending_orders()),
        ))

    def _cmd_orders(self, args):
        """Print the order table."""
        print(self.display.format_orders(self.system.order_manager.all_orders()))

    def _cmd_riders(self, args):
        """Print the rider status change logs."""
        print(self.display.format_rider_logs(self.system.riders))

    def _cmd_map(self, args):
        """Print the map with riders and active orders."""
        active = self.system.order_manager.active_orders()
        print(self.display.render_map(
            riders=self.system.riders,
            restaurants=[o.res_pos for o in active],
            customers=[o.cus_pos for o in active],
        ))

    def _cmd_tick(self, args):
        """Advance the simulation by one or more ticks and print events."""
        count = InputManager.tick_count_from_args(args)
        for _ in range(count):
            events = self.system.tick()
            if events:
                print(f"Tick {self.system.tick_count}:")
                print(self.display.format_events(events))
        print(f"Simulated time is now tick {self.system.tick_count}.")

    def _cmd_drain(self, args):
        """Advance time until every order is completed (bounded by drain_limit)."""
        limit = int(globalvar.get_config("drain_limit", 5000))
        start_tick = self.system.tick_count
        steps = 0
        while self.system.active_order_count() > 0 and steps < limit:
            events = self.system.tick()
            steps += 1
            if events:
                print(self.display.format_events(events))
        if self.system.active_order_count() > 0:
            print(f"Stopped after {steps} ticks; orders still active.")
        else:
            print(f"All orders completed in {self.system.tick_count - start_tick} ticks.")

    def _cmd_save(self, args):
        """Save the state to a JSON file."""
        path = args[0] if args else STATE_PATH
        self.system.save_state(path)
        print(f"State saved to {path}.")

    def _cmd_load(self, args):
        """Load the state from a JSON file."""
        path = args[0] if args else STATE_PATH
        self.system.load_state(path)
        print(f"State loaded from {path}.")

    def _cmd_history(self, args):
        """Print the command history."""
        if not self.inp.history:
            print("No commands yet.")
            return
        for index, text in enumerate(self.inp.history, start=1):
            print(f"{index:4d}  {text}")

    def _cmd_help(self, args):
        """Print the help text."""
        print(self.display.format_help())

    def _cmd_quit(self, args):
        """Stop the main loop."""
        self.system.shutdown()


def parse_args(argv=None):
    """Parse command-line arguments.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        Namespace with ``config``, ``log_file`` and ``debug`` attributes.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", default=None, help="path to a JSON config file")
    parser.add_argument("--log-file", default="dispatch.log", help="log file path")
    parser.add_argument("--debug", action="store_true", help="verbose logging to stderr")
    return parser.parse_args(argv)


def setup_logging(log_file, debug=False):
    """Configure logging to a file (and stderr in debug mode).

    Args:
        log_file: Path of the log file.
        debug: Enable DEBUG level and stderr output.
    """
    handlers = []
    try:
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    except OSError:
        handlers.append(logging.NullHandler())
    if debug:
        handlers.append(logging.StreamHandler(sys.stderr))
    logging.basicConfig(
        level=logging.DEBUG if debug else logging.INFO,
        handlers=handlers,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list.

    Returns:
        Process exit code.
    """
    args = parse_args(argv)
    setup_logging(args.log_file, args.debug)
    app = DispatchApp(args.config)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
