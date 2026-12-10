# -*- coding: utf-8 -*-
"""Duplicate borrowing check test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from utils.database import db_manager
from services.borrow_service import borrow_service
from services.auth_service import auth_service
from services.user_service import user_service
from config.database_mode import db_mode_manager

# SQLite mode
db_mode_manager.select_database_mode(prefer_sqlite=True)
db_mode_manager.switch_to_sqlite()


def norm(s):
    return "".join(str(s).split()).lower()


def test_duplicate_borrow_check():
    """A user cannot borrow the same book twice"""

    db_manager.execute_update(
        "INSERT OR REPLACE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, ?)",
        ('DUPUSER001', 'Test User', 'e10adc3949ba59abbe56e057f20f883e', 0)
    )

    db_manager.execute_update(
        "INSERT OR REPLACE INTO book (BookId, BookName, Auth, Category, NumStorage, NumCanBorrow) VALUES (?, ?, ?, ?, ?, ?)",
        ('DUPBOOK001', 'Python Programming', 'Zhang San', 'Computer', 5, 4)
    )

    # the user has already borrowed this book
    from datetime import datetime
    current_time = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
    db_manager.execute_update(
        "INSERT INTO user_book (StudentId, BookId, BorrowState, BorrowTime) VALUES (?, ?, ?, ?)",
        ('DUPUSER001', 'DUPBOOK001', 1, current_time)
    )

    # simulate login
    auth_service.current_user = user_service.get_user_by_id('DUPUSER001')

    success, message = borrow_service.borrow_book('DUPUSER001', 'DUPBOOK001')
    assert not success, "Duplicate borrowing should be blocked"
    assert "already" in norm(message), f"Should prompt that the book is already borrowed: {message}"
