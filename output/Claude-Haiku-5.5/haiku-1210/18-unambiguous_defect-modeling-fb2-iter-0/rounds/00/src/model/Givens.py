"""Orthogonal reduction based on Givens rotations."""

import hashlib  # noqa: F401  (not used; kept minimal)
import math

import numpy as np

_EPS = 1e-14
