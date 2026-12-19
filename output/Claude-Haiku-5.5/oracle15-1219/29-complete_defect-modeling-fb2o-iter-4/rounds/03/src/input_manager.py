"""Command parsing, input validation, and the interactive command loop."""

import logging

import config
from display import DisplayManager

logger = logging.getLogger(__name__)

DEFAULT_STATE_FILE = "dispatch_state.json"
MAX_TICKS_PER_COMMAND = 1000

BANNER = (
    "==============================================\n"
    " Food Delivery Order Dispatch Simulator\n"
    " Type 'help' for commands. Each prompt = 1 tick.\n"
    "=============================================="
)

HELP_TEXT = """Commands:
  start  (s)  [rx ry cx cy]  Place an order (restaurant x y, customer x y; 0-800)
  status (st)                Show funds, riders and their orders
  orders (o)                 Show all orders with times, distances and riders
  riders (r)                 Show every recorded rider status change
  map    (m)                 Show the ASCII map with riders and open orders
  tick   (t)  [n]            Advance the simulation by n ticks (default 1)
  save   [file]              Save parameters, riders and orders to JSON
  history (hist)             Show command history
  !!  /  !n                  Re-run the last command / history entry n
  help   (h, ?)              Show this help
  quit   (q) / exit          Exit the program"""


class InputManager:
    """Reads, validates, and dispatches user commands."""

    def __init__(self, system, display, input_func=input, output_func=print):
        """Create the input manager.

        Args:
            system: The :class:`SystemManager`.
            display: The :class:`DisplayManager`.
            input_func: Callable used to read user input (injectable).
            output_func: Callable used to print output (injectable).
        """
        self.system = system
        self.display = display
        self.command_history = []
        self._input = input_func
        self._print = output_func
        self._handlers = {}
        for names, handler in (
            (("start", "s"), self._cmd_start),
            (("status", "st"), self._cmd_status),
            (("orders", "o"), self._cmd_orders),
            (("riders", "r"), self._cmd_riders),
            (("map", "m"), self._cmd_map),
            (("tick", "t"), self._cmd_tick),
            (("save",), self._cmd_save),
            (("history", "hist"), self._cmd_history),
            (("help", "h", "?"), self._cmd_help),
            (("quit", "exit", "q"), self._cmd_quit),
        ):
            for name in names:
                self._handlers[name] = handler

    def run(self):
        """Run the main loop. Each iteration reads a command and advances one tick."""
        self._print(BANNER)
        while self.system.running_state:
            try:
                raw = self._input(self._prompt())
                self.execute(raw)
                if not self.system.running_state:
                    break
                self.system.tick()
            except (EOFError, KeyboardInterrupt):
                self._print("\nInterrupted. Shutting down.")
                self.system.shutdown()
                break
        logger.info("Command loop finished")

    def execute(self, raw):
        """Parse and run a single command line.

        Args:
            raw: The raw text entered by the user.
        """
        text = (raw or "").strip()
        if not text:
            return
        if text.startswith("!"):
            expanded = self._expand_history(text)
            if expanded is None:
                return
            text = expanded
        self.command_history.append(text)
        parts = text.split()
        name = parts[0].lower()
        args = parts[1:]
        handler = self._handlers.get(name)
        if handler is None:
            self._print(f"Unknown command '{name}'. Type 'help' for the command list.")
            return
        try:
            handler(args)
        except ValueError as exc:
            self._print(f"Input error: {exc}")
        except (EOFError, KeyboardInterrupt):
            raise
        except Exception as exc:  # noqa: BLE001 - keep the program alive
            logger.exception("Command %r failed", text)
            self._print(f"Unexpected error while running '{name}': {exc}. "
                        "System state has been preserved.")

    @staticmethod
    def parse_coordinates(tokens):
        """Validate four integer coordinates in the range 0-800.

        Args:
            tokens: Sequence of four string tokens.

        Returns:
            List of four integers.

        Raises:
            ValueError: On wrong count, non-integer, or out-of-range values.
        """
        if len(tokens) != 4:
            raise ValueError("expected 4 integers: restaurant_x restaurant_y "
                             "customer_x customer_y")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError:
                raise ValueError(f"'{token}' is not an integer")
            if not config.COORD_MIN <= value <= config.COORD_MAX:
                raise ValueError(f"coordinate {value} is out of range "
                                 f"{config.COORD_MIN}-{config.COORD_MAX}")
            values.append(value)
        return values

    def _prompt(self):
        sysm = self.system
        riders = len(sysm.riders)
        return f"[t={sysm.simulated_time} funds={sysm.funds} riders={riders}] > "

    def _expand_history(self, text):
        if text == "!!":
            if not self.command_history:
                self._print("No command history yet.")
                return None
            return self.command_history[-1]
        if text[1:].isdigit():
            index = int(text[1:])
            if 1 <= index <= len(self.command_history):
                return self.command_history[index - 1]
            self._print(f"No history entry {index}.")
            return None
        self._print("Invalid history reference. Use !! or !<number>.")
        return None

    def _cmd_start(self, args):
        tokens = list(args)
        if not tokens:
            prompt = (f"Enter restaurant x y and customer x y "
                      f"(0-{config.COORD_MAX}): ")
            tokens = self._input(prompt).replace(",", " ").split()
        values = self.parse_coordinates(tokens)
        restaurant = (values[0], values[1])
        customer = (values[2], values[3])

        order, rider, new_riders = self.system.place_order(restaurant, customer)
        grid = self.system.grid_map
        rgx, rgy = grid.to_grid(*restaurant)
        cgx, cgy = grid.to_grid(*customer)
        self._print(f"Restaurant input {restaurant} -> grid cell ({rgx},{rgy}), "
                    f"center ({order.restaurant_x},{order.restaurant_y})")
        self._print(f"Customer input {customer} -> grid cell ({cgx},{cgy}), "
                    f"center ({order.customer_x},{order.customer_y})")
        if new_riders:
            ids = ", ".join(f"#{r.rider_id}" for r in new_riders)
            self._print(f"New rider added: yes ({ids})")
        else:
            self._print("New rider added: no")
        self._print(f"Order #{order.id} created (distance {order.distance} units).")
        if rider is None:
            self._print("No rider is available; the order is queued.")
            return
        route = self.display.projected_route(rider, order)
        self._print(f"Assigned to rider #{rider.rider_id}.")
        self._print(self.display.render_route(rider, order, route))

    def _cmd_status(self, args):
        self._print(self.display.render_status())

    def _cmd_orders(self, args):
        self._print(self.display.render_orders())
        self._print(self.display.render_orders_summary())

    def _cmd_riders(self, args):
        self._print(self.display.render_rider_log())

    def _cmd_map(self, args):
        self._print(self.display.render_map())

    def _cmd_tick(self, args):
        count = 1
        if args:
            try:
                count = int(args[0])
            except ValueError:
                raise ValueError(f"'{args[0]}' is not an integer")
        if not 1 <= count <= MAX_TICKS_PER_COMMAND:
            raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
        for _ in range(count):
            self.system.tick()
        self._print(f"Advanced {count} tick(s); now t={self.system.simulated_time}.")

    def _cmd_save(self, args):
        path = args[0] if args else DEFAULT_STATE_FILE
        try:
            self.system.save_state(path)
            self._print(f"State saved to {path}.")
        except OSError as exc:
            self._print(f"Could not save state to {path}: {exc}")

    def _cmd_history(self, args):
        if not self.command_history:
            self._print("No command history yet.")
            return
        for index, entry in enumerate(self.command_history, start=1):
            self._print(f"{index:>4}  {entry}")

    def _cmd_help(self, args):
        self._print(HELP_TEXT)

    def _cmd_quit(self, args):
        self.system.shutdown()
        self._print("Goodbye.")
