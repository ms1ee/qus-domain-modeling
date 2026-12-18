"""Command parsing, validation and the interactive command loop."""

import logging

import config
from order import OrderManager
from system import SystemManager

logger = logging.getLogger(__name__)

SHORTCUTS = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "c": "config",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}


class InputManager:
    """Parses user commands, validates input and dispatches to handlers.

    Commands: start, status, orders, riders, map, tick, save, config,
    history, help, quit/exit. Shortcuts: s, st, o, r, m, t, c, h, q, x.
    ``!!`` repeats the last command and ``!N`` repeats history entry N.

    Attributes:
        command_history (list[str]): Successfully received command lines.
    """

    def __init__(self, system, order_manager, display, input_func=input, output_func=print):
        """Create an input manager.

        Args:
            system (SystemManager): Simulation system.
            order_manager (OrderManager): Order creation service.
            display (DisplayManager): Rendering service.
            input_func (callable): Function used to read a line.
            output_func (callable): Function used to write text.
        """
        self.system = system
        self.order_manager = order_manager
        self.display = display
        self.command_history = []
        self._input = input_func
        self._output = output_func
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "tick": self.cmd_tick,
            "save": self.cmd_save,
            "config": self.cmd_config,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def run(self):
        """Run the main interactive loop until the system stops."""
        self._output("Food delivery dispatch simulator. Type 'help' for commands.")
        try:
            while self.system.running_state:
                try:
                    line = self._input("dispatch> ")
                except (EOFError, KeyboardInterrupt):
                    self._output("")
                    self.system.running_state = False
                    break
                self.process_line(line)
        finally:
            self._output("Goodbye.")

    def process_line(self, line):
        """Process one raw input line.

        Args:
            line (str): Raw user input.

        Returns:
            bool: True if the line was processed (even if it was invalid).
        """
        line = line.strip()
        if not line:
            return True
        if line == "!!":
            if not self.command_history:
                self._output("No command in history.")
                return True
            line = self.command_history[-1]
        elif line.startswith("!") and line[1:].isdigit():
            index = int(line[1:])
            if not 1 <= index <= len(self.command_history):
                self._output(f"No history entry {index}.")
                return True
            line = self.command_history[index - 1]

        tokens = line.split()
        name = tokens[0].lower()
        name = SHORTCUTS.get(name, name)
        args = tokens[1:]
        handler = self._handlers.get(name)
        if handler is None:
            self._output(f"Unknown command '{tokens[0]}'. Type 'help' for commands.")
            return True

        self.command_history.append(line)
        try:
            handler(args)
        except ValueError as exc:
            self._output(f"Error: {exc}")
        except Exception:  # Error recovery: report and keep running.
            logger.exception("Unexpected error while running '%s'", line)
            self._output("Unexpected internal error; system state preserved.")
        return True

    def parse_coordinates(self, tokens):
        """Validate four coordinate tokens.

        Args:
            tokens (list[str]): Exactly four tokens: restaurant_x,
                restaurant_y, customer_x, customer_y.

        Returns:
            tuple[int, int, int, int]: Validated integers.

        Raises:
            ValueError: If the count, type or range is invalid.
        """
        if len(tokens) != 4:
            raise ValueError(
                "start needs four integers: restaurant_x restaurant_y customer_x customer_y"
            )
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer")
            if not 0 <= value <= config.MAP_SIZE:
                raise ValueError(
                    f"{value} is outside the coordinate range 0-{config.MAP_SIZE}"
                )
            values.append(value)
        return tuple(values)

    def _record_route_point(self, order, route):
        """Append the assigned rider's current position to a route list.

        Args:
            order (Order): Order being tracked.
            route (list[tuple[int, int]]): Route points collected so far.
        """
        if order.rider_id is None:
            return
        rider = self.system.find_rider(order.rider_id)
        if rider is None:
            return
        if not route or route[-1] != rider.position:
            route.append(rider.position)

    def cmd_start(self, args):
        """Create an order, dispatch it, and run until it is delivered.

        Args:
            args (list[str]): Optional four coordinates; prompted if omitted.
        """
        if not args:
            self._output("Enter restaurant_x restaurant_y customer_x customer_y:")
            args = self._input("start> ").split()
        res_x, res_y, cus_x, cus_y = self.parse_coordinates(args)
        order = self.order_manager.create_order((res_x, res_y), (cus_x, cus_y))

        riders_before = len(self.system.riders)
        self.system.schedule()
        recruited = len(self.system.riders) > riders_before
        start_tick = self.system.simulated_time

        route = []
        self._record_route_point(order, route)
        ticks = 0
        while order.status != "completed" and ticks < config.MAX_SIMULATION_TICKS:
            if not self.system.riders and self.system.funds < config.RIDER_COST:
                break
            self.system.run_tick()
            ticks += 1
            self._record_route_point(order, route)

        if order.status != "completed":
            self._output(
                f"Order #{order.id} is not completed (status: {order.status}) "
                f"after {ticks} ticks. Funds: {self.system.funds}."
            )
            return

        rider = self.system.find_rider(order.rider_id)
        speed = rider.speed if rider is not None else config.RIDER_SPEED
        self._output(f"Order #{order.id} delivered.")
        self._output(
            f"  Restaurant: input ({res_x}, {res_y}) -> cell center "
            f"({order.restaurant_x}, {order.restaurant_y})"
        )
        self._output(
            f"  Customer:   input ({cus_x}, {cus_y}) -> cell center "
            f"({order.customer_x}, {order.customer_y})"
        )
        self._output(f"  New rider recruited: {'yes' if recruited else 'no'}")
        self._output(f"  Assigned rider: #{order.rider_id} (speed {speed} units/tick)")
        self._output(
            f"  Time taken: {order.time_taken} ticks "
            f"(tick {start_tick} -> {order.completion_time})"
        )
        self._output("  Route map:")
        self._output(self.display.render_map(self.system.riders, [order], route))

    def cmd_status(self, args):
        """Show funds, riders, and any consistency problems.

        Args:
            args (list[str]): Ignored.
        """
        self._output(
            self.display.render_status(
                self.system.funds, self.system.riders, len(self.system.pending_orders)
            )
        )
        problems = self.system.check_consistency()
        if problems:
            self._output("Consistency warnings:")
            for problem in problems:
                self._output(f"  - {problem}")

    def cmd_orders(self, args):
        """Show all orders.

        Args:
            args (list[str]): Ignored.
        """
        self._output(self.display.render_orders(self.system.orders))

    def cmd_riders(self, args):
        """Show every recorded rider status change.

        Args:
            args (list[str]): Ignored.
        """
        self._output(self.display.render_rider_log(self.system.riders))

    def cmd_map(self, args):
        """Show the current map with riders and active orders.

        Args:
            args (list[str]): Ignored.
        """
        active = [order for order in self.system.orders if order.status != "completed"]
        self._output(self.display.render_map(self.system.riders, active))

    def cmd_tick(self, args):
        """Advance the simulation by one or more ticks.

        Args:
            args (list[str]): Optional tick count (default 1).
        """
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer")
        if not 1 <= count <= config.MAX_TICKS_PER_COMMAND:
            raise ValueError(
                f"tick count must be between 1 and {config.MAX_TICKS_PER_COMMAND}"
            )
        for _ in range(count):
            self.system.run_tick()
        self._output(f"Advanced {count} tick(s). Simulated time: {self.system.simulated_time}")

    def cmd_save(self, args):
        """Save parameters, riders and orders to a JSON file.

        Args:
            args (list[str]): Optional file path.
        """
        path = args[0] if args else config.DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
        except OSError as exc:
            raise ValueError(f"cannot write '{path}': {exc}")
        self._output(f"State saved to {path}")

    def cmd_config(self, args):
        """Load parameter overrides from a JSON file.

        Args:
            args (list[str]): Path to the configuration file.
        """
        if not args:
            raise ValueError("usage: config <path>")
        try:
            applied = config.load_config_file(args[0])
        except OSError as exc:
            raise ValueError(f"cannot read '{args[0]}': {exc}")
        except ValueError as exc:
            raise ValueError(f"invalid configuration: {exc}")
        self._output(f"Applied {len(applied)} parameter(s).")

    def cmd_history(self, args):
        """Show the command history.

        Args:
            args (list[str]): Ignored.
        """
        if not self.command_history:
            self._output("History is empty.")
            return
        for index, line in enumerate(self.command_history, start=1):
            self._output(f"  {index:>3}  {line}")

    def cmd_help(self, args):
        """Show available commands.

        Args:
            args (list[str]): Ignored.
        """
        self._output(
            "Commands:\n"
            "  start [rx ry cx cy]  Order delivery (restaurant then customer, 0-800)\n"
            "  status (st)          Funds, riders and their states\n"
            "  orders (o)           All orders with details\n"
            "  riders (r)           Rider status change log\n"
            "  map (m)              ASCII map of riders and active orders\n"
            "  tick [n] (t)         Advance simulated time\n"
            "  save [path]          Save state to JSON\n"
            "  config <path>        Load parameter overrides from JSON\n"
            "  history (!N, !!)     Show or repeat previous commands\n"
            "  help (h, ?)          Show this help\n"
            "  quit (q) / exit (x)  Leave the program"
        )

    def cmd_quit(self, args):
        """Stop the main loop.

        Args:
            args (list[str]): Ignored.
        """
        self.system.running_state = False
