"""System statistics and chart generation for administrators."""
from config.settings import APP_SETTINGS
from cli.console import (
    guarded,
    print_section,
    print_table,
    require_admin,
    show_menu,
)
from services.stats_service import stats_service

STATS_OPTIONS = [
    ("overview", "o", "System overview (totals)"),
    ("lowstock", "l", "Books with insufficient stock"),
    ("frequency", "f", "Circulation frequency ranking"),
    ("charts", "c", "Generate statistical charts (PNG)"),
]


@guarded
def overview_action():
    data = stats_service.get_overview()
    print_section("System overview")
    print(f"  Total books (titles)    : {data['total_books']}")
    print(f"  Total stock copies      : {data['total_copies']}")
    print(f"  Total users             : {data['total_users']}")
    print(f"  Current loans           : {data['active_loans']}")
    print(f"  Current reservations    : {data['active_reservations']}")


@guarded
def low_stock_action():
    threshold = APP_SETTINGS["low_stock_threshold"]
    print_section(f"Books with stock below {threshold}")
    print_table(stats_service.get_low_stock_books(threshold), [
        ("BookId", "Book ID", 14),
        ("BookName", "Title", 32),
        ("NumStorage", "Stock", 8),
    ])


@guarded
def frequency_action():
    print_section("Circulation frequency (most borrowed first)")
    print_table(stats_service.get_circulation_frequency(), [
        ("BookId", "Book ID", 14),
        ("BookName", "Title", 32),
        ("Times", "Times borrowed", 15),
    ])


@guarded
def charts_action():
    print_section("Chart generation")
    paths = stats_service.generate_charts()
    if not paths:
        print("  No charts were generated (no data available or plotting failed).")
        return
    for path in paths:
        print(f"  Saved: {path}")


def run_statistics_menu(back_label="Back to administrator menu"):
    if not require_admin():
        return
    actions = {
        "overview": overview_action,
        "lowstock": low_stock_action,
        "frequency": frequency_action,
        "charts": charts_action,
    }
    while True:
        choice = show_menu("SYSTEM STATISTICS", STATS_OPTIONS, back_label=back_label)
        if choice == "back":
            return
        action = actions.get(choice)
        if action is not None:
            action()
