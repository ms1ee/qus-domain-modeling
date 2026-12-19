"""Main menu: login, registration, system information and navigation into role menus."""
import sys

from cli.admin_menu import run_admin_menu
from cli.ui import (
    MenuItem,
    ask_password,
    ask_validated,
    error,
    info,
    print_header,
    run_menu,
    success,
)
from cli.user_menu import run_user_menu
from config.settings import FILE_PATHS
from services.auth_service import auth_service
from services.book_service import book_service
from services.user_service import user_service
from utils.database import db_manager
from utils.logger import LOG_FILE_PATH_PLACEHOLDER if False else None  # noqa: placeholder removed below
from utils.validators import validator
