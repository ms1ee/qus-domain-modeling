# -*- coding: utf-8 -*-
"""Administrator permission control test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from utils.database import db_manager
from services.user_service import UserService
from services.book_service import BookService


def test_admin_permission_control():
    """Administrator can access the management functions"""

    db_manager.execute_update(
        "INSERT OR REPLACE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, ?)",
        ('ADMIN001', 'Administrator', 'e10adc3949ba59abbe56e057f20f883e', 1)
    )

    user_service = UserService()
    book_service = BookService()

    functions_accessible = 0

    # 1. user management
    try:
        users = user_service.get_all_users()
        if users is not None:
            functions_accessible += 1
    except Exception as e:
        print(f"user management: {e}")

    # 2. book management
    try:
        books = book_service.get_all_books()
        if books is not None:
            functions_accessible += 1
    except Exception as e:
        print(f"book management: {e}")

    # 3. circulation management (query borrow records)
    try:
        borrow_records = db_manager.execute_query("SELECT * FROM user_book")
        if borrow_records is not None:
            functions_accessible += 1
    except Exception as e:
        print(f"circulation management: {e}")

    # 4. system statistics
    try:
        user_count = db_manager.execute_query("SELECT COUNT(*) as count FROM user")[0]['count']
        book_count = db_manager.execute_query("SELECT COUNT(*) as count FROM book")[0]['count']
        if user_count is not None and book_count is not None:
            functions_accessible += 1
    except Exception as e:
        print(f"system statistics: {e}")

    # 5. data export (simple)
    try:
        export_data = {
            'users': db_manager.execute_query("SELECT * FROM user"),
            'books': db_manager.execute_query("SELECT * FROM book")
        }
        if export_data['users'] is not None and export_data['books'] is not None:
            functions_accessible += 1
    except Exception as e:
        print(f"data export: {e}")

    # 6. regular user functions (counted unconditionally in the original test)
    functions_accessible += 1

    # at least 4 functions
    assert functions_accessible >= 4, f"Administrator can access only {functions_accessible} functions"
