"""Shared lattice geometry used by the maze generators.

Cells are placed on a lattice whose origin parity matches the start point.
Each lattice cell maps to matrix position origin + 2 * index, and walls
between neighbouring lattice cells live at the midpoint of the two cells.
"""

# Up, right, down, left (wall index order used by the Prim generator)
DIRECTIONS = ((-1, 0), (0, 1), (1, 0), (0, -1))


def lattice_origin(start_point):
    """Return the lattice origin (row parity, column parity) for a start point."""
    return (int(start_point[0]) % 2, int(start_point[1]) % 2)


def lattice_shape(size, origin):
    """Return the number of lattice cells along each axis."""
    rows, cols = size
    return (len(range(origin[0], rows, 2)), len(range(origin[1], cols, 2)))


def lattice_to_matrix(index, origin):
    """Convert a lattice index to a matrix [row, column] position."""
    return (origin[0] + 2 * index[0], origin[1] + 2 * index[1])
