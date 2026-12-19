"""Default data storage path management."""

import os


class DataStorageManager:
    """Manages the default location of matrix data files.

    Matrix data files in the default storage are stored as comma-separated values.
    """

    def __init__(self, defaultDataPath=None):
        if defaultDataPath is None:
            project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            defaultDataPath = os.path.join(os.path.dirname(project_root), "data")
        self.defaultDataPath = defaultDataPath

    def default_input_path(self):
        """Return the path of the default matrix input file."""
        return os.path.join(self.defaultDataPath, "matrix.txt")

    def ensure_directory(self):
        """Create the default data directory if it does not exist."""
        os.makedirs(self.defaultDataPath, exist_ok=True)
        return self.defaultDataPath

    def save_matrix(self, name, A):
        """Save a matrix as comma-separated values under the default data path."""
        import numpy as np

        self.ensure_directory()
        path = os.path.join(self.defaultDataPath, name)
        np.savetxt(path, np.atleast_2d(np.asarray(A, dtype=float)), delimiter=",", fmt="%.17g")
        return path
