"""Command-line entry point for the food delivery dispatch simulator.

Run with::

    python src/main.py [--config config.json] [--log-level INFO]

Each loop iteration reads one command and then advances the simulation by one
tick, so riders move as the user interacts with the system.
"""

import argparse
import logging
import math
import sys

import globalvar
from display import DisplayManager
from input_manager import InputManager
from order import OrderManager
from order_model import STATUS_COMPLETED, STATUS_REJECTED, validate_coordinates
from path_planner import PathPlanner, manhattan
from rider import IDLE
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

DEFAULT_STATE_FILE = "dispatch_state.json"

HELP_TEXT = """Commands:
  start [rx ry cx cy]  create an order (restaurant then customer, 0-1000)
                       shortcut: n
  status               system funds, riders and their orders     shortcut: s
  orders               details of all orders                     shortcut: o
  riders               status-change records of all riders       shortcut: r
  map                  ASCII map with riders, orders and routes  shortcut: m
  history              list recent commands
  save [file]          save state to a JSON file
  help                 show this help                            shortcut: ? / h
  quit | exit          leave the program                         shortcut: q
Shortcuts: !! repeats the last command, !N repeats history entry N."""


class DispatchApp:
    """Wires the managers together and runs the interactive loop."""

    def __init__(self, config_path=None):
        """Initialise system state and collaborators.

        Args:
            config_path: Optional JSON configuration file path.

        Raises:
            OSError: If the configuration file cannot be read.
            ValueError: If the configuration file is invalid.
        """
        init_system()
        self.system = SystemManager()
        if config_path:
            self.system.load_config(config_path)
        self.orders = OrderManager()
        self.display = DisplayManager()
        self.inputs = InputManager()
        self.planner = PathPlanner()

    # ------------------------------------------------------------------
    # Main loop
    # ------------------------------------------------------------------
    def run(self, input_func=input, output=print):
        """Run the interactive loop until the user quits.

        Args:
            input_func: Callable that reads a line of input.
            output: Callable that prints a line of output.
        """
        output("Food Delivery Dispatch Simulator. Type 'help' for commands.")
        while self.system.is_running():
            try:
                raw = input_func("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                output("")
                break
            try:
                text = self.inputs.resolve(raw)
                if text is None:
                    continue
                command, args = self.inputs.parse(text)
                self.execute(command, args, input_func, output)
                if not self.system.is_running():
                    break
                events = self.system.tick()
                self._report_events(events, output)
                self.system.check_consistency()
            except ValueError as exc:
                output(f"Input error: {exc}")
            except Exception as exc:  # error recovery: keep the loop alive
                logger.exception("Unexpected error handling command %r", raw)
                output(f"Unexpected error: {exc}. System state preserved; try again.")
        output("Goodbye.")

    def execute(self, command, args, input_func, output):
        """Dispatch a parsed command to its handler.

        Args:
            command: Normalised command name.
            args: Command arguments.
            input_func: Input callable for interactive prompts.
            output: Output callable.

        Raises:
            ValueError: For unknown commands or invalid arguments.
        """
        if command == "start":
            self._cmd_start(args, input_func, output)
        elif command == "status":
            output(f"Tick: {self.system.tick_count}")
            output(self.display.render_status(self.system.funds, self.system.riders))
        elif command == "orders":
            output(self.display.render_orders(self.orders.all_orders()))
        elif command == "riders":
            output(self.display.render_rider_logs(self.system.riders))
        elif command == "map":
            output(self._render_full_map())
        elif command == "history":
            if not self.inputs.history:
                output("History is empty.")
            for index, item in enumerate(self.inputs.history, start=1):
                output(f"  {index:>3}: {item}")
        elif command == "save":
            path = args[0] if args else DEFAULT_STATE_FILE
            self.system.save_state(path)
            output(f"State saved to {path}")
        elif command == "help":
            output(HELP_TEXT)
        elif command in ("quit", "exit"):
            output("Shutting down...")
            self.system.stop()
        else:
            raise ValueError(f"unknown command '{command}'. Type 'help' for commands.")

    # ------------------------------------------------------------------
    # Command handlers
    # ------------------------------------------------------------------
    def _cmd_start(self, args, input_func, output):
        """Create an order, recruit if needed, assign it and show the route."""
        if args:
            if len(args) != 4:
                raise ValueError("start expects 4 integers: rx ry cx cy")
            coords = validate_coordinates(args)
        else:
            output("Enter order coordinates (restaurant then customer, 0-1000):")
            coords = self.inputs.prompt_coordinates(input_func, output)
            if coords is None:
                return

        order = self.orders.create_order(*coords)
        pending = len(self.orders.pending_orders())
        new_rider = self.system.maybe_recruit(pending)
        try:
            rider = self.orders.assign_order(order)
        except RuntimeError as exc:
            order.status = STATUS_REJECTED
            raise ValueError(f"order #{order.id} rejected: {exc}") from exc

        output(f"Order #{order.id} created at tick {order.start_time}")
        output(f"  Restaurant grid location: {order.res_pos} (input {order.raw_res_pos})")
        output(f"  Customer grid location:   {order.cus_pos} (input {order.raw_cus_pos})")
        if new_rider is not None:
            output(f"  New rider added: yes (rider #{new_rider.rider_id}, funds now {self.system.funds})")
        else:
            output("  New rider added: no")
        output(f"  Assigned rider: #{rider.rider_id} (speed {rider.speed} units/tick)")

        if rider.current_order is order:
            route = [rider.position] + rider.path
            route = route + self.planner.plan(order.res_pos, order.cus_pos)
            total = sum(manhattan(a, b) for a, b in zip(route, route[1:]))
            ticks = math.ceil(total / rider.speed) if rider.speed else 0
            output(f"  Estimated time to deliver: {ticks} ticks ({total} units)")
            output(self.display.render_map(riders=[rider], orders=[order], routes=[route]))
        else:
            position = rider.active_order_count
            output(
                f"  Rider #{rider.rider_id} is busy; order queued "
                f"(rider has {position} active order(s))."
            )
            output(self.display.render_map(riders=[rider], orders=[order]))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _render_full_map(self):
        """Render the map showing all riders, active orders and routes."""
        active = [
            o for o in self.orders.all_orders()
            if o.status not in (STATUS_COMPLETED, STATUS_REJECTED)
        ]
        routes = [
            [r.position] + r.path
            for r in self.system.riders
            if r.state != IDLE and r.path
        ]
        return self.display.render_map(self.system.riders, active, routes)

    @staticmethod
    def _report_events(events, output):
        """Print pickup and delivery notifications produced by a tick."""
        for event in events:
            if event["event"] == "arrived_at_merchant":
                output(
                    f"[tick {event['time']}] Rider #{event['rider_id']} picked up "
                    f"order #{event['order_id']}"
                )
            elif event["event"] == "delivered_to_customer":
                output(
                    f"[tick {event['time']}] Rider #{event['rider_id']} delivered "
                    f"order #{event['order_id']}"
                )


def main(argv=None):
    """Parse arguments, configure logging and run the application.

    Args:
        argv: Optional argument list (defaults to ``sys.argv[1:]``).

    Returns:
        int: Process exit status.
    """
    parser = argparse.ArgumentParser(description="Food delivery dispatch simulator")
    parser.add_argument("--config", help="JSON file with system parameters")
    parser.add_argument(
        "--log-level", default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="logging verbosity (default: WARNING)",
    )
    parser.add_argument("--log-file", help="write logs to this file instead of stderr")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        filename=args.log_file,
    )
    try:
        app = DispatchApp(args.config)
    except (OSError, ValueError) as exc:
        print(f"Startup error: {exc}", file=sys.stderr)
        return 1
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
