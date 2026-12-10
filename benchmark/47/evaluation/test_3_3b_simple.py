#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""3.3b Book deletion test (pytest)"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../src'))


def test_3_3b_book_delete_simple():
    """A book with no circulation records can be deleted"""
    from utils.database import db_manager
    from services.book_service import book_service

    test_book_id = 'DELETE-TEST-001'

    db_manager.execute_update('DELETE FROM user_book WHERE BookId = ?', (test_book_id,))
    db_manager.execute_update('DELETE FROM book WHERE BookId = ?', (test_book_id,))

    # add a test book (no circulation records)
    success, result = book_service.add_book(
        book_name='Book To Delete',
        book_id=test_book_id,
        auth='Test Author',
        category='Test',
        publisher='Test Publisher',
        publish_time='2023-01-01',
        num_storage=1
    )
    assert success, f"Adding the test book failed: {result}"

    book = book_service.get_book_by_id(test_book_id)
    assert book, "The test book does not exist"

    borrow_count = db_manager.execute_query(
        'SELECT COUNT(*) as count FROM user_book WHERE BookId = ? AND BorrowState = 1',
        (test_book_id,)
    )[0]['count']
    assert borrow_count == 0, f"The book has unreturned borrow records: {borrow_count}"

    success, result = book_service.delete_book(test_book_id)
    assert success, f"Deletion failed: {result}"

    remaining_book = book_service.get_book_by_id(test_book_id)
    assert remaining_book is None, "The book record still exists after deletion"
