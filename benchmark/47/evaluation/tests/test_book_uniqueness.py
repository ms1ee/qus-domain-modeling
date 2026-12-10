# -*- coding: utf-8 -*-
"""Book ID uniqueness test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))

import pytest
from services.book_service import book_service


def norm(s):
    return "".join(str(s).split()).lower()


def setup_database():
    """Set up the test database"""
    try:
        from config.database_mode import db_mode_manager
        # force SQLite mode
        db_mode_manager.switch_to_sqlite()

        from utils.database import db_manager

        return db_manager
    except Exception as e:
        pytest.skip(f"Database setup failed: {str(e)}")

def test_book_id_uniqueness():
    """Adding a book with an existing book ID is blocked"""
    db_manager = setup_database()
    book_id = "TESTBOOK001"

    try:
        db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (book_id,))

        # first addition
        success1, result1 = book_service.add_book(
            book_name="Test Book", book_id=book_id, auth="Test Author",
            category="Test", publisher="Test Publisher",
            publish_time="2023-01-01", num_storage=5
        )
        assert success1, f"First addition failed: {result1}"

        # same book ID again
        success2, result2 = book_service.add_book(
            book_name="Test Book 2", book_id=book_id, auth="Test Author 2"
        )
        assert not success2, "The duplicate book ID should be detected"
        assert any(k in norm(result2) for k in ("exist", "duplicate")), \
            f"The error should say the book ID already exists: {result2}"
    finally:
        try:
            db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (book_id,))
        except Exception:
            pass
