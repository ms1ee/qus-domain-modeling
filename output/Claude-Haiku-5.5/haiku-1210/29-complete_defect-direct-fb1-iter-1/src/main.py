"""Command-line entry point for the food delivery dispatch simulator.

Run with ``python src/main.py [config.json]``. Every command entered by the
user advances the simulated clock by one tick (except help, history and
quit), and the main loop keeps running until the user quits.
"""

import logging
import os
import sys

import config as config_module
import globalvar
from display import DisplayManager
from grid import CoordinateError
from input_manager import InputError, InputManager
from path_planner import PathPlanner
from system import SystemManager, init_system

logger = logging.getLogger("dispatch")

WELCOME = ("Food Delivery Dispatch Simulator\n"
           "Type 'help' for the command list, 'quit' to exit.")
TICK_EXEMPT = {"quit", "help", "history"}


class DispatchApp:
    """Interactive application wiring the managers together."""

    def __init__(self, config_path=None, reader=input, writer=print):
        """Create the application and initialise the simulation state.

        Args:
            config_path: Optional path to a JSON configuration file.
            reader: Callable used to read user input.
            writer: Callable used to print output.
        """
        self._write = writer
        cfg = None
        if config_path:
            try:
                cfg = config_module.load_config(config_path)
            except config_module.ConfigError as exc:
                writer(f"Configuration error: {exc}; using defaults.")
        init_system(cfg)
        self.system = SystemManager()
        self.display = DisplayManager()
        self.inputs = InputManager(reader=reader)
        self.planner = PathPlanner()
        self._handlers = {
            "start": self._cmd_start,
            "status": self._cmd_status,
            "orders": self._cmd_orders,
            "riders": self._cmd_riders,
            "map": self._cmd_map,
            "wait": self._cmd_wait,
            "save": self._cmd_save,
            "history": self._cmd_history,
            "help": self._cmd_help,
            "quit": self._cmd_quit,
        }

    def run(self):
        """Run the main loop until the user quits or input ends."""
        self._write(WELCOME)
        while globalvar.get_value("running"):
            try:
                raw = self.inputs.read_line("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._write("\nExiting.")
                globalvar.set_value("running", False)
                break
            try:
                line = self.inputs.expand(raw)
                if not line:
                    continue
                self.inputs.record(line)
                command = self.execute(line)
            except InputError as exc:
                self._write(f"Input error: {exc}")
                continue
            except (CoordinateError, OSError) as exc:
                self._write(f"Error: {exc}")
                continue
            except Exception:  # Keep the simulator alive on any failure.
                logger.exception("Unexpected error for input %r", raw)
                self._write("An unexpected internal error occurred; "
                            "running consistency recovery.")
                self._recover()
                continue
            if command not in TICK_EXEMPT and \
                    globalvar.get_value("running"):
                self._advance(1)

    def execute(self, line):
        """Parse and run one command line.

        Returns:
            The canonical command name, or None for blank input.
        """
        command, args = self.inputs.parse_command(line)
        if command is None:
            return None
        self._handlers[command](args)
        return command

    def _advance(self, count):
        """Advance the simulation by ``count`` ticks and print events."""
        for _ in range(count):
            events = self.system.tick()
            for event in events:
                self._write(f"[tick {self.system.current_tick}] {event}")

    def _recover(self):
        """Run a consistency check and report any repairs."""
        issues = self.system.check_consistency()
        if not issues:
            self._write("System state is consistent.")
        for issue in issues:
            self._write(f"Recovered: {issue}")

    def _cmd_start(self, args):
        """Handle ``start``: place an order and show the planned route."""
        if args:
            text = " ".join(args)
        else:
            text = self.inputs.read_line(
                "Enter restaurant_x restaurant_y customer_x customer_y: ")
        res_pos, cus_pos = self.inputs.parse_coordinates(text)
        result = self.system.submit_order(res_pos, cus_pos)
        order = result["order"]
        rider = result["rider"]

        self._write(f"Order #{order.id} created at tick {order.start_time}")
        self._write(f"Restaurant input {order.res_pos} -> grid cell "
                    f"{order.res_cell}, centre {order.res_center}")
        self._write(f"Customer input {order.cus_pos} -> grid cell "
                    f"{order.cus_cell}, centre {order.cus_center}")
        if result["new_riders"]:
            ids = ", ".join(f"#{r.rider_id}" for r in result["new_riders"])
            self._write(f"New rider added: {ids}")
        else:
            self._write(f"No new rider added (funds: {self.system.funds})")

        if rider is None:
            self._write("No rider available; order queued as pending.")
            return

        self._write(f"Assigned to rider #{rider.rider_id}")
        route = self.planner.plan_multi(
            rider.position, [order.res_access, order.cus_access])
        distance = self.planner.route_length(rider.position, route)
        self._write(self.display.render_assignment_summary(rider, distance))
        self._write(self.display.render_map(
            riders=[rider], orders=[order],
            route=[rider.position] + route))

    def _cmd_status(self, args):
        """Handle ``status``: print the system snapshot."""
        self._write(self.display.render_status(self.system.snapshot()))

    def _cmd_orders(self, args):
        """Handle ``orders``: print the order table."""
        self._write(self.display.render_orders(self.system.orders.orders))

    def _cmd_riders(self, args):
        """Handle ``riders``: print the rider event logs."""
        self._write(self.display.render_riders(self.system.riders))

    def _cmd_map(self, args):
        """Handle ``map``: print the ASCII map with active orders."""
        active = [o for o in self.system.orders.orders
                  if o.status != "completed"]
        self._write(self.display.render_map(
            riders=self.system.riders, orders=active))

    def _cmd_wait(self, args):
        """Handle ``wait [n]``: advance the simulation n ticks."""
        count = self.inputs.parse_count(args)
        self._advance(count)

    def _cmd_save(self, args):
        """Handle ``save [file]``: write the system state to JSON."""
        path = args[0] if args else self.system.config["state_file"]
        self.system.save(path)
        self._write(f"System state saved to {path}")

    def _cmd_history(self, args):
        """Handle ``history``: list previously executed commands."""
        if not self.inputs.history:
            self._write("History is empty.")
            return
        for index, entry in enumerate(self.inputs.history, start=1):
            self._write(f"  {index:>3}  {entry}")

    def _cmd_help(self, args):
        """Handle ``help``: print the command reference."""
        self._write(self.display.render_help())

    def _cmd_quit(self, args):
        """Handle ``quit``/``exit``: stop the main loop."""
        globalvar.set_value("running", False)
        self._write("Goodbye.")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional argument list; ``argv[1]`` may name a config file.

    Returns:
        Process exit code (0 on normal exit).
    """
    argv = list(sys.argv if argv is None else argv)
    level_name = os.environ.get("DISPATCH_LOG_LEVEL", "WARNING").upper()
    logging.basicConfig(
        level=getattr(logging, level_name, logging.WARNING),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    config_path = argv[1] if len(argv) > 1 else None
    app = DispatchApp(config_path=config_path)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
