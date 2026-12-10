# -*- coding: utf-8 -*-
"""Borrowing quantity limit check test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))

from utils.database import db_manager
from services.borrow_service import BorrowService
from services.auth_service import auth_service
from services.user_service import user_service


def norm(s):
    return "".join(str(s).split()).lower()


def test_borrow_limit_check():
    """A regular user who has borrowed 5 books cannot borrow a 6th"""

    db_manager.execute_update(
        "INSERT OR REPLACE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, ?)",
        ('LIMUSER001', 'Regular User', 'e10adc3949ba59abbe56e057f20f883e', 0)
    )

    for i in range(15):
        db_manager.execute_update(
            "INSERT OR REPLACE INTO book (BookId, BookName, Auth, Category, NumStorage, NumCanBorrow) VALUES (?, ?, ?, ?, ?, ?)",
            (f'LIM{i:03d}', f'Test Book {i}', 'Test Author', 'Computer', 5, 5)
        )

    borrow_service = BorrowService()

    # the regular user has borrowed 5 books
    for i in range(5):
        db_manager.execute_update(
            "INSERT INTO user_book (StudentId, BookId, BorrowState, BorrowTime, CreateTime, UpdateTime) VALUES (?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
            ('LIMUSER001', f'LIM{i:03d}', 1)
        )

    # simulate login
    auth_service.current_user = user_service.get_user_by_id('LIMUSER001')

    # 6th book
    success, message = borrow_service.borrow_book('LIMUSER001', 'LIM005')
    assert not success, "The 6th borrow of a regular user should be blocked"
    assert any(k in norm(message) for k in ("limit", "exceed", "maximum")), \
        f"Should prompt that the limit is reached: {message}"

    # administrator: limit 10 (plan 4.2d: "an admin has borrowed 10 books")
    db_manager.execute_update(
        "INSERT OR REPLACE INTO user (StudentId, Name, Password, IsAdmin) VALUES (?, ?, ?, ?)",
        ('LIMADMIN001', 'Admin User', 'e10adc3949ba59abbe56e057f20f883e', 1)
    )
    for i in range(5):
        db_manager.execute_update(
            "INSERT INTO user_book (StudentId, BookId, BorrowState, BorrowTime, CreateTime, UpdateTime) VALUES (?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
            ('LIMADMIN001', f'LIM{i:03d}', 1)
        )
    auth_service.current_user = user_service.get_user_by_id('LIMADMIN001')

    # 6th book: within the administrator limit
    success, message = borrow_service.borrow_book('LIMADMIN001', 'LIM005')
    assert success, f"An administrator with 5 books should be able to borrow: {message}"

    for i in range(6, 10):
        db_manager.execute_update(
            "INSERT INTO user_book (StudentId, BookId, BorrowState, BorrowTime, CreateTime, UpdateTime) VALUES (?, ?, ?, datetime('now'), datetime('now'), datetime('now'))",
            ('LIMADMIN001', f'LIM{i:03d}', 1)
        )

    # 11th book
    success, message = borrow_service.borrow_book('LIMADMIN001', 'LIM010')
    assert not success, "The 11th borrow of an administrator should be blocked"
    assert any(k in norm(message) for k in ("limit", "exceed", "maximum")), \
        f"Should prompt that the limit is reached: {message}"
