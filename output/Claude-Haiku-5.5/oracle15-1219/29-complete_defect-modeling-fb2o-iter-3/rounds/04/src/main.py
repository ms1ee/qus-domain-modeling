"""Command-line entry point for the Food Delivery Order Dispatch simulator.

Run with ``python src/main.py [--config path/to/config.json]``.
Every loop iteration represents one simulated tick: after each accepted
command the simulation advances by ``ticks_per_command`` ticks.
"""

import logging
import math
import sys

from display import DisplayManager
from input_manager import InputManager
from system import init_system

logger = logging.getLogger("dispatch")

BANNER = "Food Delivery Order Dispatch System - type 'help' for commands."
HELP_TEXT = """Commands:
  start [rx ry cx cy]  Place an order (restaurant then customer, 0-800).
                       Prompts for the four values if none are given.
  status (s)           Show funds, riders and their orders.
  orders (o)           Show all orders.
  riders (r)           Show each rider's status-change log.
  map (m)              Show the ASCII map of riders and active orders.
  tick [n] (t)         Advance the simulation n ticks (default 1).
  history (hist)       Show command history.
  !!                   Repeat the previous command.
  help (h, ?)          Show this help.
  quit (q, exit)       Save state and exit.
"""


class App:
    """Wires the system, display and input managers into a REPL.

    Attributes:
        system: SystemManager instance.
        display: DisplayManager instance.
        inputs: InputManager instance.
        out: Callable used for output.
    """

    def __init__(self, config_path=None, reader=input, writer=print):
        """Create the application.

        Args:
            config_path: Optional configuration file path.
            reader: Callable used to read input lines.
            writer: Callable used to print output.
        """
        self.system = init_system(config_path)
        self.display = DisplayManager()
        self.inputs = InputManager(reader, writer)
        self.out = writer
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

    def run(self):
        """Run the interactive main loop until the system stops."""
        self.out(BANNER)
        self.out(HELP_TEXT)
        while self.system.is_running:
            try:
                line = self.inputs.read_line("> ")
            except EOFError:
                self.out("")
                self._shutdown()
                break
            except KeyboardInterrupt:
                self.out("")
                self._shutdown()
                break
            if not line:
                continue
            name = None
            try:
                name, args = self.inputs.parse_command(line)
                self._handlers[name](args)
            except ValueError as exc:
                self.out(f"Error: {exc}")
            except Exception:  # pylint: disable=broad-except
                logger.exception("Command failed")
                self.out("Internal error: the command failed, but the system "
                         "state was preserved. See dispatch.log for details.")
            if self.system.is_running and name not in (None, "tick", "quit"):
                self._advance(int(self.system.config["ticks_per_command"]))

    def _advance(self, count):
        """Advance the simulation and print notable events.

        Args:
            count: Number of ticks to run.
        """
        for _ in range(count):
            report = self.system.tick_once()
            tick = report["tick"]
            for order in report["completed"]:
                self.out(f"[tick {tick}] Order #{order.id} delivered by rider "
                         f"#{order.rider_id}. Delivery fee credited.")
            for rider in report["hired"]:
                self.out(f"[tick {tick}] New rider #{rider.rider_id} hired "
                         f"(funds now {self.system.funds}).")
            for order, rider in report["assigned"]:
                self.out(f"[tick {tick}] Queued order #{order.id} assigned "
                         f"to rider #{rider.rider_id}.")

    def cmd_start(self, args):
        """Handle the ``start`` command: create and assign an order.

        Args:
            args: Optional four coordinate strings.
        """
        if args:
            coords = self.inputs.parse_coordinates(args)
        else:
            coords = self.inputs.prompt_coordinates()
        rx, ry, cx, cy = coords
        order = self.system.order_manager.create_order((rx, ry), (cx, cy))
        hired = self.system.try_recruit()
        assigned = self.system.order_manager.assign_pending()
        rider = next((r for o, r in assigned if o is order), None)

        planner = self.display.planner
        rest_cell = planner.grid_map.cell_of(rx, ry)
        cust_cell = planner.grid_map.cell_of(cx, cy)
        self.out(f"Order #{order.id} accepted.")
        self.out(f"Restaurant: ({rx}, {ry}) -> grid cell (col {rest_cell[0]}, "
                 f"row {rest_cell[1]}), center {order.res_pos}")
        self.out(f"Customer:   ({cx}, {cy}) -> grid cell (col {cust_cell[0]}, "
                 f"row {cust_cell[1]}), center {order.cus_pos}")
        if hired:
            ids = ", ".join(f"#{r.rider_id}" for r in hired)
            self.out(f"New rider added: yes ({ids})")
        else:
            self.out("New rider added: no")

        if rider is None:
            self.out(f"No rider available; order #{order.id} is queued.")
            return

        start = (rider.x, rider.y)
        points = planner.plan_order_route(start, order.res_pos, order.cus_pos)
        distance = planner.route_distance(start, points)
        eta = math.ceil(distance / rider.speed)
        cells = planner.route_cells(start, points)
        self.out(self.display.render_route(rider, points, distance, eta))
        self.out(self.display.render_map(self.system.riders,
                                         [order], cells))

    def cmd_status(self, _args):
        """Handle the ``status`` command."""
        self.out(self.display.render_status(self.system))

    def cmd_orders(self, _args):
        """Handle the ``orders`` command."""
        self.out(self.display.render_orders(self.system.order_manager.orders))

    def cmd_riders(self, _args):
        """Handle the ``riders`` command."""
        self.out(self.display.render_rider_logs(self.system.riders))

    def cmd_map(self, _args):
        """Handle the ``map`` command."""
        self.out(self.display.render_map(self.system.riders,
                                         self.system.order_manager.orders))

    def cmd_tick(self, args):
        """Handle the ``tick [n]`` command.

        Args:
            args: Optional tick count between 1 and 1000.

        Raises:
            ValueError: If the count is invalid.
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError as exc:
                raise ValueError("tick count must be an integer") from exc
            if not 1 <= count <= 1000:
                raise ValueError("tick count must be between 1 and 1000")
        self._advance(count)

    def cmd_history(self, _args):
        """Handle the ``history`` command."""
        history = self.inputs.command_history
        if not history:
            self.out("No commands yet.")
            return
        for index, entry in enumerate(history, start=1):
            self.out(f"{index:>4}  {entry}")

    def cmd_help(self, _args):
        """Handle the ``help`` command."""
        self.out(HELP_TEXT)

    def cmd_quit(self, _args):
        """Handle the ``quit`` command by saving state and stopping."""
        self._shutdown()

    def _shutdown(self):
        """Save state and stop the main loop."""
        saved = self.system.save_state()
        self.system.is_running = False
        if saved:
            self.out(f"State saved to {self.system.config['data_file']}.")
        else:
            self.out("Warning: state could not be saved.")
        self.out("Goodbye.")


def main(argv=None):
    """Program entry point.

    Args:
        argv: Optional list of command-line arguments (without program name).

    Returns:
        Process exit code.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    config_path = None
    if "--config" in args:
        index = args.index("--config")
        if index + 1 >= len(args):
            print("Error: --config requires a file path")
            return 2
        config_path = args[index + 1]
    logging.basicConfig(
        filename="dispatch.log",
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    app = App(config_path)
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
