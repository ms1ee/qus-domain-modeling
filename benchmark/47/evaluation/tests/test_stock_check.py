# -*- coding: utf-8 -*-
"""Stock check test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))

import pytest
from services.borrow_service import borrow_service
from services.auth_service import auth_service
from services.user_service import user_service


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

def test_stock_check():
    """A book with 0 available copies cannot be borrowed"""
    db_manager = setup_database()
    book_id = "TESTZEROSTOCK"
    user_id = "TESTUSERSTOCK"

    try:
        db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (book_id,))
        db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (user_id,))

        db_manager.execute_update("""
            INSERT INTO user (StudentId, Name, Password, IsAdmin, tel)
            VALUES (?, ?, ?, ?, ?)
        """, (user_id, "Test User", "hashedpwd", 0, "test@test.com"))

        # book with 0 available copies
        db_manager.execute_update("""
            INSERT INTO book (BookName, BookId, Auth, NumStorage, NumCanBorrow)
            VALUES (?, ?, ?, ?, ?)
        """, ("Test Book", book_id, "Test Author", 1, 0))

        # simulate login
        user = user_service.get_user_by_id(user_id)
        if user:
            auth_service.current_user = user

        success, result = borrow_service.borrow_book(user_id, book_id)
        assert not success, "A book with 0 available copies should not be borrowable"
        assert any(k in norm(result) for k in ("stock", "available")), \
            f"Should prompt insufficient stock: {result}"
    finally:
        try:
            db_manager.execute_update("DELETE FROM book WHERE BookId = ?", (book_id,))
            db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (user_id,))
        except Exception:
            pass
