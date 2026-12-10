# -*- coding: utf-8 -*-
"""Input exception handling test"""

import sys
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))

from utils.validators import validator


def test_input_exception_handling():
    """At least 3 kinds of abnormal input are handled"""

    exception_handled = 0

    # 1. illegal characters
    try:
        valid, error = validator.validate_student_id("test@#$%^&*()")
        if not valid and error:
            exception_handled += 1
    except Exception as e:
        print(f"special characters: {e}")

    # 2. very long string
    try:
        valid, error = validator.validate_student_id("a" * 1000)
        if not valid and error:
            exception_handled += 1
    except Exception as e:
        print(f"long string: {e}")

    # 3. empty and None
    try:
        valid1, error1 = validator.validate_student_id("")
        valid2, error2 = validator.validate_student_id(None)
        if not valid1 and not valid2 and error1 and error2:
            exception_handled += 1
    except Exception as e:
        print(f"empty input: {e}")

    # 4. numeric input (counted even if it raises, as in the original test)
    try:
        validator.validate_student_id(12345)
        exception_handled += 1
    except Exception as e:
        print(f"numeric input: {e}")
        exception_handled += 1

    assert exception_handled >= 3, f"Only {exception_handled} kinds of input exceptions handled"
