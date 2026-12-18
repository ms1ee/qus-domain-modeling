"""Reusable console input helpers with validation loops."""

from __future__ import annotations


def ask(prompt: str, default: str | None = None) -> str:
    suffix = f" [{default}]" if default not in (None, "") else ""
    try:
        raw = input(f"{prompt}{suffix}: ").strip()
    except EOFError as exc:
        raise SystemExit("\nInput closed. Exiting.") from exc
    if raw == "" and default is not None:
        return str(default)
    return raw


def ask_nonempty(prompt: str, default: str | None = None) -> str:
    while True:
        value = ask(prompt, default)
        if value:
            return value
        print("  A value is required.")


def ask_float(
    prompt: str,
    minimum: float | None = None,
    maximum: float | None = None,
    default: float | None = None,
) -> float:
    default_text = None if default is None else f"{default:g}"
    while True:
        raw = ask(prompt, default_text)
        try:
            value = float(raw)
        except ValueError:
            print("  Invalid number, please try again.")
            continue
        if minimum is not None and value < minimum:
            print(f"  Value must be at least {minimum:g}.")
            continue
        if maximum is not None and value > maximum:
            print(f"  Value must be at most {maximum:g}.")
            continue
        return value


def ask_yes_no(prompt: str, default: bool = False) -> bool:
    raw = ask(f"{prompt} (y/n)", "y" if default else "n").lower()
    return raw.startswith("y")


def ask_choice(prompt: str, options: list[str]) -> int:
    """Show numbered options and return the 0-based index of the chosen one."""
    for number, option in enumerate(options, start=1):
        print(f"  {number}. {option}")
    while True:
        raw = ask(prompt)
        try:
            index = int(raw)
        except ValueError:
            print("  Please enter an option number.")
            continue
        if 1 <= index <= len(options):
            return index - 1
        print("  Option out of range.")
