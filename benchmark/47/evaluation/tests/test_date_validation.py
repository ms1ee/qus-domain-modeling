# -*- coding: utf-8 -*-
"""Date format validation test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))

import pytest
from utils.validators import validator


def norm(s):
    return "".join(str(s).split()).lower()


def test_date_format_validation():
    """Date format validation"""
    for value in ("2023/13/01", "2023-02-30", "abcd-ef-gh"):
        valid, error = validator.validate_date(value)
        assert not valid, f"{value} should fail validation"
        assert any(k in norm(error) for k in ("format", "yyyy-mm-dd", "valid")), error
