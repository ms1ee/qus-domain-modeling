"""Command-line entry point for the food delivery dispatch simulator."""

import logging
import sys

from config import LOG_FILE, STATE_FILE
from display import DisplayManager
from input_manager import InputManager
from system import init_system

HELP_TEXT = """Commands:
  start [rx ry cx cy]  Create an order (restaurant then customer, 0-800)
  status (st)          Funds, riders and their state
  orders (o)           Table of all orders
  riders (r)           Status change log of all riders
  map (m)              ASCII map with riders and orders
  wait [n] (w)         Advance simulation by n ticks (default 1)
  save                 Save state to JSON file
  history (hist)       Show command history
  !! / !n              Repeat previous command / history entry n
  help (h)             Show this help
  quit (q), exit       Leave the program"""


def handle_start(system, display, inp, args):
    """Process the ``start`` command.

    Args:
        system (SystemManager): The running system.
        display (DisplayManager): Renderer.
        inp (InputManager): Input helper.
        args (list[str]): Inline coordinate tokens (may be empty).

    Returns:
        str: Text to print.
    """
    if args:
        tokens = args
    else:
        line = inp.read_line(
            "Enter restaurant_x restaurant_y customer_x customer_y: ")
        tokens = line.replace(",", " ").split()
    coords = inp.parse_coordinates(tokens)
    result = system.submit_order(*coords)
    lines = [
        f"Order #{result['order_id']} accepted.",
        f"Restaurant grid point: {result['restaurant']}",
        f"Customer grid point:   {result['customer']}",
        f"New rider added: {'yes' if result['new_rider'] else 'no'}",
        f"Assigned rider: #{result['rider_id']}  speed={result['speed']} units/tick",
        f"Route length: {result['distance']} units, ETA: {result['eta_ticks']} ticks",
        display.render_map(riders=[result["rider"]],
                           orders=[result["order"]],
                           route=result["route"]),
    ]
    return "\n".join(lines)


def dispatch_command(name, args, system, display, inp):
    """Execute a parsed command and return its output text.

    Args:
        name (str): Canonical command name.
        args (list[str]): Command arguments.
        system (SystemManager): The running system.
        display (DisplayManager): Renderer.
        inp (InputManager): Input helper.

    Returns:
        str: Output text.
    """
    if name == "start":
        return handle_start(system, display, inp, args)
    if name == "status":
        return display.render_status(system)
    if name == "orders":
        return display.render_orders(system.order_manager.orders)
    if name == "riders":
        return display.render_rider_log(system.riders)
    if name == "map":
        pending = [o for o in system.order_manager.orders if o.status != "completed"]
        return display.render_map(riders=system.riders, orders=pending)
    if name == "wait":
        ticks = inp.parse_positive_int(args, default=1)
        system.tick(ticks)
        return f"Advanced {ticks} tick(s). Time is now {system.simulated_time}."
    if name == "save":
        ok = system.save_state(STATE_FILE)
        return f"State saved to {STATE_FILE}." if ok else "Failed to save state."
    if name == "history":
        if not inp.command_history:
            return "History is empty."
        return "\n".join(f"{i:>3}  {cmd}"
                         for i, cmd in enumerate(inp.command_history, 1))
    if name == "help":
        return HELP_TEXT
    if name == "quit":
        system.is_running = False
        return "Goodbye."
    return "Unknown command. Type 'help' for the command list."


def run(system, display, inp, output=print):
    """Run the main command loop until the system stops.

    Each loop iteration represents one simulated tick: the simulation is
    advanced after every command has been processed.

    Args:
        system (SystemManager): The running system.
        display (DisplayManager): Renderer.
        inp (InputManager): Input helper.
        output (callable): Function used to print output.
    """
    logger = logging.getLogger("dispatch.main")
    output(HELP_TEXT)
    while system.is_running:
        try:
            line = inp.read_line("dispatch> ")
        except (EOFError, KeyboardInterrupt):
            output("\nExiting.")
            break
        try:
            line = inp.expand_history(line)
            name, args = inp.parse_command(line)
            if name is None:
                pass
            else:
                output(dispatch_command(name, args, system, display, inp))
        except ValueError as exc:
            output(f"Input error: {exc}")
        except RuntimeError as exc:
            output(f"Order failed: {exc}")
        except Exception:  # pragma: no cover - safety net
            logger.exception("Unexpected error while processing command")
            output("An internal error occurred; system state was preserved.")
        system.tick(1)
        system.verify_consistency()


def main():
    """Program entry point."""
    logging.basicConfig(
        level=logging.INFO,
        filename=LOG_FILE,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    system = init_system()
    display = DisplayManager()
    inp = InputManager()
    print("Food Delivery Order Dispatch System")
    print(f"Funds: {system.funds}  Recruitment cost: {system.recruitment_cost}")
    run(system, display, inp)
    return 0


if __name__ == "__main__":
    sys.exit(main())
