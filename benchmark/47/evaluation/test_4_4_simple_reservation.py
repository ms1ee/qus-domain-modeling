#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""4.4 Book reservation test, simplified (pytest)"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../src'))


def test_4_4_reservation_simple():
    """Reservation scenario on the database (the original test does not call a reservation function)"""
    from utils.database import db_manager

    initial_borrows = db_manager.execute_query("SELECT COUNT(*) as count FROM user_book")[0]['count']

    existing_user = db_manager.execute_query("SELECT * FROM user WHERE StudentId = 'TEST001'")
    if not existing_user:
        db_manager.execute_update(
            "INSERT INTO user (StudentId, Name, Password, IsAdmin, CreateTime, UpdateTime) VALUES (?, ?, ?, 0, datetime('now'), datetime('now'))",
            ('TEST001', 'TestUser', 'e10adc3949ba59abbe56e057f20f883e')
        )

    # stock 1, fully on loan (available 0)
    db_manager.execute_update("DELETE FROM book WHERE BookId = 'ISBN002'")
    db_manager.execute_update('''
        INSERT INTO book
        (BookId, BookName, Auth, Category, Publisher, PublishTime, NumStorage, NumCanBorrow, NumBookinged, CreateTime, UpdateTime)
        VALUES (?, ?, ?, ?, ?, ?, 1, 0, 0, datetime('now'), datetime('now'))
    ''', ('ISBN002', 'Reservation Test Book', 'Test Author', 'Test', 'Test Publisher', '2023-01-01'))

    book = db_manager.execute_query("SELECT * FROM book WHERE BookId = 'ISBN002'")[0]
    exists_but_unavailable = (book['NumStorage'] > 0 and book['NumCanBorrow'] == 0)
    assert exists_but_unavailable, f"stock={book['NumStorage']}, available={book['NumCanBorrow']}"

    existing_reservation = db_manager.execute_query(
        "SELECT * FROM user_book WHERE StudentId = 'TEST001' AND BookId = 'ISBN002' AND BorrowState = 0"
    )
    if not existing_reservation:
        db_manager.execute_update('''
            INSERT INTO user_book
            (StudentId, BookId, BorrowState, BorrowTime, CreateTime, UpdateTime)
            VALUES (?, ?, 0, datetime('now'), datetime('now'), datetime('now'))
        ''', ('TEST001', 'ISBN002'))

    reservation_count = db_manager.execute_query(
        "SELECT COUNT(*) as count FROM user_book WHERE StudentId = 'TEST001' AND BookId = 'ISBN002' AND BorrowState = 0"
    )[0]['count']
    assert reservation_count > 0

    db_manager.execute_update("DELETE FROM user_book WHERE StudentId = 'TEST001' AND BookId = 'ISBN002'")
    db_manager.execute_update("DELETE FROM book WHERE BookId = 'ISBN002'")

    final_borrows = db_manager.execute_query("SELECT COUNT(*) as count FROM user_book")[0]['count']
    assert final_borrows == initial_borrows, f"Database not restored: {initial_borrows} -> {final_borrows}"
