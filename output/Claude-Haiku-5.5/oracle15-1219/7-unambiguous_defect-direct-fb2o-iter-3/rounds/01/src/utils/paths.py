"""Filesystem location helpers."""
import os


def project_root():
    """Return the project root directory (the parent of src/)."""
    here = os.path.abspath(__file__)
    return os.path.dirname(os.path.dirname(os.path.dirname(here)))


def data_dir():
    """Return the directory used for persistent data files."""
    return os.path.join(project_root(), "data")
