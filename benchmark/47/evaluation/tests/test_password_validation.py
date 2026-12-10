# -*- coding: utf-8 -*-
"""Password strength validation test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))

import pytest
from utils.validators import validator


def norm(s):
    return "".join(str(s).split()).lower()


def test_password_strength_validation():
    """Password strength validation"""

    # empty password
    valid, error = validator.validate_password("")
    assert not valid, "An empty password should fail validation"
    assert any(k in norm(error) for k in ("empty", "required")), error

    # short password (5 characters)
    valid, error = validator.validate_password("12345")
    assert not valid, "A 5-character password should fail validation"
    assert any(k in norm(error) for k in ("length", "6", "short", "least")), error

    # too long (33 characters)
    valid, error = validator.validate_password("a" * 33)
    assert not valid, "A 33-character password should fail validation"
    assert any(k in norm(error) for k in ("length", "32", "long", "exceed")), error
