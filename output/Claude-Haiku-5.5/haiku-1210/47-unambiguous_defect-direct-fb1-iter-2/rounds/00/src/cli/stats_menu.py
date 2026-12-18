"""System statistics menu (administrator)."""
from cli.console import Menu, MenuItem, info, print_table, require_admin, section, success, warning_placeholder
from services.stats_service import stats_service
