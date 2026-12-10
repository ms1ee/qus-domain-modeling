# -*- coding: utf-8 -*-
"""Database connection exception handling test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from utils.database import db_manager


def test_database_connection_exception():
    """A wrong database path is handled without crashing"""

    original_path = db_manager.db_path
    db_manager.db_path = '/nonexistent/path/test.db'
    try:
        result = db_manager.test_connection()
    except Exception as e:
        # the original test also accepts a raised exception
        print(f"exception caught - {e}")
        return
    finally:
        db_manager.db_path = original_path
    assert not result, "test_connection should report failure for a wrong database path"
