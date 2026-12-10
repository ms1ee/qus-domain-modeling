# -*- coding: utf-8 -*-
"""System logging test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))

import pytest
from utils.logger import log_operation, log_error, log_system_event
from config.settings import FILE_PATHS


def test_system_logging():
    """Three kinds of operations are logged"""

    try:
        log_operation("User Login", "TEST001", "user login test")
        log_system_event("Book Borrowing", "borrow operation test")
        log_error("Data Modification", "modify operation test error")
    except Exception as e:
        pytest.fail(f"Test failed: {str(e)}")

    log_file = os.path.join(FILE_PATHS.get('log_dir', 'logs'), 'system.log')
    assert os.path.exists(log_file), f"Log file not found: {log_file}"
    with open(log_file, 'r', encoding='utf-8') as f:
        log_content = f.read()

    assert "User Login" in log_content, "User operation log not recorded"
    assert "Book Borrowing" in log_content, "System event log not recorded"
    assert "Data Modification" in log_content, "Error log not recorded"
    assert "TEST001" in log_content, "User of the operation not recorded"
