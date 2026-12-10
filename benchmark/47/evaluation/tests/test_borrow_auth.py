# -*- coding: utf-8 -*-
"""Borrowing authentication check test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))

import pytest
from services.borrow_service import borrow_service
from services.auth_service import auth_service


def norm(s):
    return "".join(str(s).split()).lower()


def test_borrow_authentication_check():
    """A user who is not logged in cannot borrow"""
    auth_service.logout()

    try:
        success, result = borrow_service.borrow_book("TESTUSER", "TESTBOOK001")
    except Exception as e:
        pytest.fail(f"Test failed: {str(e)}")
    assert not success, "A user who is not logged in should be blocked from borrowing"
    assert any(k in norm(result) for k in ("login", "logged", "authenticat")), \
        f"Should prompt for authentication: {result}"
