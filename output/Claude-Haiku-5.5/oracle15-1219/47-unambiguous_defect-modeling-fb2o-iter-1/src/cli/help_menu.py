"""Help menu with input format instructions, function descriptions and shortcut keys."""
from cli.console import Menu
from cli.help_text import show_help


def help_menu():
    menu = Menu(
        "HELP",
        [
            ("i", "Input format instructions", lambda: show_help("input")),
            ("f", "Function descriptions", lambda: show_help("functions")),
            ("s", "Shortcut keys", lambda: show_help("shortcuts")),
            ("g", "General guide", lambda: show_help("general")),
        ],
        help_topic="general",
    )
    return menu.run()
