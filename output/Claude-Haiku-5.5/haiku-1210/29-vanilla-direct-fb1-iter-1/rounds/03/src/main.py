"""Command-line entry point for the food delivery dispatch simulator.

Commands:
    start [rx ry cx cy]  Create an order and dispatch it.
    status               Show funds, riders and their orders.
    orders               List all orders.
    riders               Show every rider's status-change history.
    map                  Show the ASCII map.
    tick [n]             Advance the simulation by n ticks (default 1).
    check                Run system consistency checks.
    save [path]          Save state to a JSON file.
    history              Show command history.
    help                 Show help.
    quit / exit          Leave the program.

Shortcuts: s, st, o, r, m, t, c, sv, h, ?, q, x and "!!" (repeat last).
"""

import logging
import math
import sys

import globalvar
import system
from display import DisplayManager
from order import dispatch_pending, submit_order
from path_planner import PathPlanner
from system import SystemManager

MAP_SIZE = 800
MAX_TICKS_PER_COMMAND = 1000
DEFAULT_SAVE_PATH = "dispatch_state.json"

ALIASES = {
    "s": "start",
    "st": "status",
    "o": "orders",
    "r": "riders",
    "m": "map",
    "t": "tick",
    "c": "check",
    "sv": "save",
    "h": "help",
    "?": "help",
    "q": "quit",
    "x": "exit",
}

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Dispatch an order (restaurant then customer, 0-800)
  status               System funds and rider status
  orders               All orders
  riders               Rider status-change history
  map                  ASCII map
  tick [n]             Advance simulation by n ticks (default 1)
  check                Consistency check
  save [path]          Save state as JSON
  history              Command history
  help                 This help
  quit / exit          Leave the program
Shortcuts: s st o r m t c sv h ? q x !!"""


class InputManager:
    """Handles command reading, parsing, aliases and history."""

    def __init__(self):
        """Create the input manager and enable readline history if present."""
        self.history = []
        try:  # Optional on some platforms (e.g. Windows).
            import readline  # noqa: F401
        except ImportError:
            pass

    def read_command(self, prompt="food> "):
        """Read one raw line from the user.

        Returns:
            str | None: The line, or None on end-of-file / interrupt.
        """
        try:
            return input(prompt)
        except (EOFError, KeyboardInterrupt):
            return None

    def record(self, line):
        """Store a non-empty command in the history."""
        if line.strip():
            self.history.append(line.strip())

    def last_command(self):
        """Return the most recent command, or None."""
        return self.history[-1] if self.history else None

    @staticmethod
    def resolve(line):
        """Split a line into a canonical command name and arguments.

        Args:
            line (str): Raw input line.

        Returns:
            tuple[str, list[str]]: Command name (lower-case) and arguments.
        """
        parts = line.strip().split()
        if not parts:
            return "", []
        cmd = parts[0].lower()
        return ALIASES.get(cmd, cmd), parts[1:]

    @staticmethod
    def parse_coordinate_text(text):
        """Parse four integers separated by spaces or commas.

        Args:
            text (str): Raw coordinate text.

        Returns:
            list[int]: Four validated coordinates.

        Raises:
            ValueError: If the count, type or range is wrong.
        """
        tokens = text.replace(",", " ").split()
        if len(tokens) != 4:
            raise ValueError(
                f"expected 4 integers (restaurant x y, customer x y), got {len(tokens)}")
        values = []
        for token in tokens:
            try:
                value = int(token)
            except ValueError as exc:
                raise ValueError(f"'{token}' is not an integer") from exc
            if not 0 <= value <= MAP_SIZE:
                raise ValueError(f"coordinate {value} is out of range 0-{MAP_SIZE}")
            values.append(value)
        return values


def build_route(rider, order):
    """Build the planned polyline from a rider's position through the order.

    Args:
        rider (Rider): Assigned rider.
        order (Order): Order being dispatched.

    Returns:
        list[tuple[int, int]]: Points from the rider's position to the
        restaurant and then to the customer.
    """
    points = [rider.position]
    points += PathPlanner.plan(points[-1], order.res_pos)
    points += PathPlanner.plan(points[-1], order.cus_pos)
    return points


def cmd_start(args, inp, display):
    """Handle the ``start`` command: create and dispatch an order."""
    if args:
        text = " ".join(args)
    else:
        text = input("Enter restaurant x y and customer x y (0-800): ")
    coords = InputManager.parse_coordinate_text(text)
    order, rider, recruited = submit_order((coords[0], coords[1]),
                                           (coords[2], coords[3]))
    print(f"Order #{order.id} created.")
    print(f"  Restaurant grid centre: {order.res_pos}")
    print(f"  Customer grid centre:   {order.cus_pos}")
    funds = SystemManager.get_funds()
    if recruited:
        print(f"  New rider recruited: yes (cost {system.CONFIG['recruit_cost']}, "
              f"funds now {funds})")
    else:
        print("  New rider recruited: no")
    if rider is None:
        print(f"  No rider available; order is pending (funds {funds}).")
        return
    print(f"  Assigned rider: #{rider.rider_id} at {rider.position}, "
          f"state={'idle (queued)' if rider.is_idle() else 'busy'}")
    route = build_route(rider, order)
    length = PathPlanner.route_length(route)
    est_ticks = math.ceil(length / rider.speed) if rider.speed > 0 else 0
    print(f"  Speed: {rider.speed} units/tick; route length {length} units; "
          f"estimated time {est_ticks} ticks (excludes queued orders)")
    print("  Route map:")
    print(display.render_map(SystemManager.get_riders(),
                             globalvar.get_value("orders"), route))


def cmd_tick(args):
    """Handle the ``tick`` command: advance the simulation."""
    n = 1
    if args:
        try:
            n = int(args[0])
        except ValueError as exc:
            raise ValueError(f"tick count '{args[0]}' is not an integer") from exc
    if not 1 <= n <= MAX_TICKS_PER_COMMAND:
        raise ValueError(f"tick count must be between 1 and {MAX_TICKS_PER_COMMAND}")
    for _ in range(n):
        SystemManager.tick_all()
        assigned = dispatch_pending()
        for order in assigned:
            print(f"  Order #{order.id} assigned to rider #{order.rider_id}")
    print(f"Advanced {n} tick(s). Current tick: {globalvar.get_value('tick', 0)}")


def cmd_save(args):
    """Handle the ``save`` command."""
    path = args[0] if args else DEFAULT_SAVE_PATH
    SystemManager.save_state(path)
    print(f"State saved to {path}")


def print_help():
    """Print the command help text."""
    print(HELP_TEXT)


def dispatch_command(line, inp, display):
    """Execute one command line.

    Args:
        line (str): Raw input line.
        inp (InputManager): Input helper (for history).
        display (DisplayManager): Display helper.

    Returns:
        bool: False when the program should stop, True otherwise.
    """
    if line.strip() == "!!":
        previous = inp.last_command()
        if previous is None:
            print("No previous command.")
            return True
        print(f"Repeating: {previous}")
        line = previous
    cmd, args = InputManager.resolve(line)
    if not cmd:
        return True
    if cmd == "start":
        cmd_start(args, inp, display)
    elif cmd == "status":
        print(display.status_report(SystemManager.get_riders(),
                                    SystemManager.get_funds(),
                                    globalvar.get_value("tick", 0)))
    elif cmd == "orders":
        print(display.orders_report(globalvar.get_value("orders") or []))
    elif cmd == "riders":
        print(display.riders_report(SystemManager.get_riders()))
    elif cmd == "map":
        print(display.render_map(SystemManager.get_riders(),
                                 globalvar.get_value("orders") or []))
    elif cmd == "tick":
        cmd_tick(args)
    elif cmd == "check":
        issues = SystemManager.check_consistency()
        print("System state consistent." if not issues
              else "Issues:\n  " + "\n  ".join(issues))
    elif cmd == "save":
        cmd_save(args)
    elif cmd == "history":
        for index, entry in enumerate(inp.history, 1):
            print(f"{index:>4}  {entry}")
    elif cmd == "help":
        print_help()
    elif cmd in ("quit", "exit"):
        globalvar.set_value("running", False)
        print("Goodbye.")
        return False
    else:
        print(f"Unknown command '{cmd}'. Type 'help' for the command list.")
    return True


def parse_argv(argv):
    """Parse the minimal command-line options.

    Args:
        argv (list[str]): Arguments excluding the program name.

    Returns:
        str | None: Path given with ``--config``, if any.
    """
    config_path = None
    index = 0
    while index < len(argv):
        if argv[index] == "--config" and index + 1 < len(argv):
            config_path = argv[index + 1]
            index += 2
        else:
            index += 1
    return config_path


def main(argv=None):
    """Run the interactive simulator main loop.

    Args:
        argv (list[str] | None): Command-line arguments; defaults to sys.argv.

    Returns:
        int: Process exit code.
    """
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s: %(message)s")
    argv = sys.argv[1:] if argv is None else argv
    config_path = parse_argv(argv)
    if config_path:
        try:
            system.load_config(config_path)
        except (OSError, ValueError) as exc:
            print(f"Could not load config: {exc}. Using defaults.")

    system.init_system()
    inp = InputManager()
    display = DisplayManager()
    print("Food Delivery Order Dispatch System (type 'help' for commands)")

    while globalvar.get_value("running", False):
        line = inp.read_command()
        if line is None:
            print()
            break
        if not line.strip():
            continue
        inp.record(line)
        try:
            if not dispatch_command(line, inp, display):
                break
        except ValueError as exc:
            print(f"Input error: {exc}")
        except Exception as exc:  # Error recovery: keep the session alive.
            logging.exception("unexpected error")
            print(f"Internal error: {exc}. System state preserved; continue.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
