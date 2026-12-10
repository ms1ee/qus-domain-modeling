# -*- coding: utf-8 -*-
"""Student ID format validation test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))

import pytest
from utils.validators import validator


def norm(s):
    return "".join(str(s).split()).lower()


def test_student_id_validation():
    """Student ID format validation"""

    # empty string
    valid, error = validator.validate_student_id("")
    assert not valid, "An empty student ID should fail validation"
    assert any(k in norm(error) for k in ("empty", "required")), error

    # too long (21 characters)
    valid, error = validator.validate_student_id("a" * 21)
    assert not valid, "A 21-character student ID should fail validation"
    assert any(k in norm(error) for k in ("length", "20", "long", "exceed")), error

    # special characters
    valid, error = validator.validate_student_id("test@#$")
    assert not valid, "A student ID with special characters should fail validation"
    assert any(k in norm(error) for k in ("alphanumeric", "special", "letter", "digit", "number", "illegal", "character")), error
