# -*- coding: utf-8 -*-
import sys
import os
import numpy as np
import pytest
import io
import re
from contextlib import redirect_stdout

# Add src directory to Python path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '../../src'))

from model.LU import LU_factorization
from model.Gram_Schmidt import gram_schmidt
from model.HouseHold import householder_reflection
from model.Givens import givens_rotation
from model.URV import URV_factorization
from utils import matrixFromFile, auxiliary

NUMBER = re.compile(r'[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?|nan|inf', re.IGNORECASE)


def check_consistent_precision(output, array):
    """PRD 2.3: formatted matrix output with consistent decimal precision.
    Every element of the matrix is printed in fixed-point notation with the same number of decimal places (at least one)."""
    tokens = NUMBER.findall(output)
    assert len(tokens) == array.size, f"Expected {array.size} printed values, found {len(tokens)}: {output!r}"
    decimals = set()
    for num_str in tokens:
        assert re.fullmatch(r'[-+]?\d+\.\d+', num_str), f"Number not in fixed-point decimal format: {num_str}"
        decimals.add(len(num_str.split('.')[1]))
    assert len(decimals) == 1, f"Inconsistent decimal precision: {sorted(decimals)} decimal places in {output!r}"

def test_lu_output_format():
    """Test output format compliance of LU factorization"""
    input_file = os.path.join(os.path.dirname(__file__), '../data/LU.txt')
    matrix = matrixFromFile.load_array(input_file, 'LU')

    L, U, P = LU_factorization(matrix)

    # Capture print_array output
    f = io.StringIO()
    with redirect_stdout(f):
        auxiliary.print_array(L)
    output = f.getvalue()

    check_consistent_precision(output, L)

def test_qr_output_format():
    """Test output format compliance of QR factorization"""
    input_file = os.path.join(os.path.dirname(__file__), '../data/GramSchmidt.txt')
    matrix = matrixFromFile.load_array(input_file, 'QR')

    Q, R = gram_schmidt(matrix)

    # Test Q matrix format
    f = io.StringIO()
    with redirect_stdout(f):
        auxiliary.print_array(Q)
    output = f.getvalue()

    check_consistent_precision(output, Q)

def test_hr_output_format():
    """Test output format compliance of Householder reflection"""
    input_file = os.path.join(os.path.dirname(__file__), '../data/Household.txt')
    matrix = matrixFromFile.load_array(input_file, 'HR')

    Q, R = householder_reflection(matrix)

    f = io.StringIO()
    with redirect_stdout(f):
        auxiliary.print_array(Q)
    output = f.getvalue()

    check_consistent_precision(output, Q)

def test_gr_output_format():
    """Test output format compliance of Givens rotation"""
    input_file = os.path.join(os.path.dirname(__file__), '../data/Givens.txt')
    matrix = matrixFromFile.load_array(input_file, 'GR')

    Q, R = givens_rotation(matrix)

    f = io.StringIO()
    with redirect_stdout(f):
        auxiliary.print_array(Q)
    output = f.getvalue()

    check_consistent_precision(output, Q)

def test_urv_output_format():
    """Test output format compliance of URV factorization"""
    input_file = os.path.join(os.path.dirname(__file__), '../data/URV.txt')
    matrix = matrixFromFile.load_array(input_file, 'URV')

    U, R, V = URV_factorization(matrix)

    f = io.StringIO()
    with redirect_stdout(f):
        auxiliary.print_array(U)
    output = f.getvalue()

    check_consistent_precision(output, U)

if __name__ == "__main__":
    test_lu_output_format()
    test_qr_output_format()
    test_hr_output_format()
    test_gr_output_format()
    test_urv_output_format()
    print("All output format tests passed")