"""Command parsing, input validation and the interactive main loop."""

import logging

import config
import globalvar
import persistence
from display import DisplayManager
from order import OrderManager

logger = logging.getLogger(__name__)

DEFAULT_STATE_FILE = "dispatch_state.json"
COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")

COMMAND_ALIASES = {
    "start": "start", "s": "start",
    "status": "status", "st": "status",
    "orders": "orders", "o": "orders",
    "riders": "riders", "r": "riders",
    "map": "map", "m": "map",
    "wait": "wait", "w": "wait",
    "save": "save",
    "history": "history", "hist": "history",
    "help": "help", "h": "help", "?": "help",
    "quit": "quit", "q": "quit",
    "exit": "exit", "x": "exit",
}

WELCOME = ("Food Delivery Dispatch Simulator\n"
           "Type 'help' for commands. Each command advances the simulation by one tick.")

HELP_TEXT = """Commands (shortcut in brackets):
  start [rx ry cx cy]  (s)  Create an order: restaurant then customer coordinates (0-800)
  status               (st) Show funds, riders and their orders
  orders               (o)  Show all orders with timings and assigned riders
  riders               (r)  Show every rider status change event log
  map                  (m)  Show the ASCII map with riders and active orders
  wait [n]             (w)  Advance the simulation by n ticks (default 1, max 1000)
  save [file]          Save parameters, riders and orders to JSON
  history              List commands entered in this session
  !!                   Repeat the previous command
  help                 (h)  Show this help
  quit / exit          (q/x) Leave the simulator"""


class InputManager:
    """Parses user commands and drives the simulation main loop."""

    def __init__(self, system, display=None, order_manager=None,
                 input_func=None, output_func=None, state_path=DEFAULT_STATE_FILE):
        """Create the input manager.

        Args:
            system: SystemManager instance.
            display: Optional DisplayManager.
            order_manager: Optional OrderManager.
            input_func: Callable used to read a line (defaults to input).
            output_func: Callable used to print text (defaults to print).
            state_path: Default file used by the save command.
        """
        self.system = system
        self.display = display or DisplayManager()
        self.order_manager = order_manager or OrderManager()
        self._input = input_func or input
        self._output = output_func or print
        self.state_path = state_path
        self.history = []
        self._handlers = {
            "start": self.cmd_start,
            "status": self.cmd_status,
            "orders": self.cmd_orders,
            "riders": self.cmd_riders,
            "map": self.cmd_map,
            "wait": self.cmd_wait,
            "save": self.cmd_save,
            "history": self.cmd_history,
            "help": self.cmd_help,
            "quit": self.cmd_quit,
            "exit": self.cmd_quit,
        }

    def _print(self, text):
        """Write text through the configured output function."""
        self._output(text)

    @staticmethod
    def parse_int(text, label):
        """Parse ``text`` as an integer with a readable error message."""
        try:
            return int(str(text).strip())
        except ValueError:
            raise ValueError(f"{label} must be an integer, got '{text}'.") from None

    def _ask(self, prompt):
        """Prompt for a value, converting end-of-input into a ValueError."""
        try:
            return self._input(prompt)
        except (EOFError, KeyboardInterrupt):
            raise ValueError("input cancelled") from None

    def parse_coordinates(self, args):
        """Return four integer coordinates, prompting for any that are missing.

        Raises:
            ValueError: If too many values are given or a value is not an integer.
        """
        if len(args) > 4:
            raise ValueError(f"expected 4 coordinates, got {len(args)}.")
        values = []
        for index, label in enumerate(COORD_LABELS):
            if index < len(args):
                raw = args[index]
            else:
                raw = self._ask(f"  {label} (0-{config.MAP_SIZE}): ")
            values.append(self.parse_int(raw, label))
        return values

    def _advance(self, ticks):
        """Advance the simulation and report any deliveries."""
        for _ in range(ticks):
            completed = self.system.tick()
            for order in completed:
                self._print(f"[t={self.system.current_tick}] Order #{order.id} delivered "
                            f"to {order.cus_pos} by rider {order.rider_id}.")

    def execute(self, line):
        """Execute one command line.

        Raises:
            ValueError: For unknown commands or invalid arguments.
        """
        normalized = line.replace(",", " ").replace("[", " ").replace("]", " ")
        parts = normalized.split()
        word = parts[0].lower()
        args = parts[1:]
        name = COMMAND_ALIASES.get(word)
        if name is None:
            raise ValueError(f"unknown command '{word}'. Type 'help' for the command list.")
        self._handlers[name](args)

    def run(self):
        """Run the interactive loop until quit, EOF or a stop request.

        Each loop iteration executes one command and then advances the
        simulated clock by one tick.
        """
        self._print(WELCOME)
        while globalvar.get_value("running", True):
            try:
                line = self._input("dispatch> ")
            except (EOFError, KeyboardInterrupt):
                self._print("\nExiting.")
                self.system.stop()
                break
            line = line.strip()
            if not line:
                continue
            if line == "!!":
                if not self.history:
                    self._print("Input error: no previous command to repeat.")
                    continue
                line = self.history[-1]
                self._print(f"Repeating: {line}")
            self.history.append(line)
            try:
                self.execute(line)
            except ValueError as exc:
                self._print(f"Input error: {exc}")
            except Exception as exc:  # error recovery: keep the simulator alive
                logger.exception("Command '%s' failed", line)
                self._print(f"Error: {exc}. System state preserved; try again.")
            if not globalvar.get_value("running", True):
                break
            self._advance(1)

    # ----- command handlers ---------------------------------------------------
    def cmd_start(self, args):
        """Create and dispatch an order from four coordinates."""
        values = self.parse_coordinates(args)
        order = self.order_manager.create_order(values)
        try:
            result = self.system.dispatch_order(order)
        except Exception:
            self.order_manager.discard(order)
            raise
        order.accepted_tick = None
        self._print(self.display.format_order_result(result))
        self._print(self.display.render_map(riders=self.system.riders,
                                            orders=[order],
                                            route=result["route"]))

    def cmd_status(self, args):
        """Show the system snapshot and a consistency check."""
        snapshot = self.system.snapshot()
        self._print(self.display.format_status(snapshot))
        issues = self.system.check_consistency()
        if issues:
            self._print("Consistency issues: " + "; ".join(issues))
        else:
            self._print("Consistency check: OK")

    def cmd_orders(self, args):
        """Show the details of all orders."""
        self._print(self.display.format_orders(self.order_manager.all_orders()))

    def cmd_riders(self, args):
        """Show every recorded rider event."""
        self._print(self.display.format_rider_logs(self.system.riders))

    def cmd_map(self, args):
        """Show the ASCII map with riders and active orders."""
        self._print(self.display.render_map(riders=self.system.riders,
                                            orders=self.order_manager.active_orders()))

    def cmd_wait(self, args):
        """Advance the simulation by a number of ticks."""
        ticks = self.parse_int(args[0], "ticks") if args else 1
        if not 1 <= ticks <= 1000:
            raise ValueError("ticks must be between 1 and 1000.")
        self._advance(ticks)
        self._print(f"Advanced {ticks} tick(s). Current tick: {self.system.current_tick}.")

    def cmd_save(self, args):
        """Save the current state to a JSON file."""
        path = args[0] if args else self.state_path
        persistence.save_state(path, self.system, self.order_manager.all_orders())
        self._print(f"State saved to {path}.")

    def cmd_history(self, args):
        """List commands entered in this session."""
        if not self.history:
            self._print("No commands entered yet.")
            return
        self._print("\n".join(f"{i:>3}: {cmd}" for i, cmd in enumerate(self.history, 1)))

    def cmd_help(self, args):
        """Show the command reference."""
        self._print(HELP_TEXT)

    def cmd_quit(self, args):
        """Request that the simulator exit."""
        self.system.stop()
        self._print("Goodbye.")
