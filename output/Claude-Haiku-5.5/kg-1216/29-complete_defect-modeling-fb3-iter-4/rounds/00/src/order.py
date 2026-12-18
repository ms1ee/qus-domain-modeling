"""Order management: creation, rider assignment and lookup.

``find_best_rider_for_order`` implements the distance-first strategy: the
closest rider to the restaurant wins, with a penalty for each order a rider
already carries so that load is balanced among competing riders.
"""

import logging
from typing import List, Optional, Sequence

from __future__ import annotations  # noqa: placeholder replaced below
