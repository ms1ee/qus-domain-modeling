# -*- coding: utf-8 -*-
"""Encrypted password storage test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))

import pytest
from services.user_service import user_service
from utils.encrypt import encryptor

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

def test_password_encryption():
    """Password is stored as an MD5 hash"""
    db_manager = setup_database()
    student_id = "TESTPWD001"  # letters and digits only
    password = "password123"

    try:
        db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (student_id,))

        success, result = user_service.register_user(student_id, "Test User", password)
        assert success, f"User registration failed: {result}"

        results = db_manager.execute_query("SELECT Password FROM user WHERE StudentId = ?", (student_id,))
        assert results, "User not saved to the database"
        stored_password = results[0]['Password']

        assert len(stored_password) == 32, "Stored password should be 32 characters"
        assert stored_password != password, "Password is not encrypted"
        assert stored_password == encryptor.md5_hash(password), "MD5 hash is incorrect"
    finally:
        try:
            db_manager.execute_update("DELETE FROM user WHERE StudentId = ?", (student_id,))
        except Exception:
            pass
