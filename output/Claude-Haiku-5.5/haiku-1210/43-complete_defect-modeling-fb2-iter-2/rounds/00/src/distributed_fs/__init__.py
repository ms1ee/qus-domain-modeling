"""Simplified distributed file system package.

Architecture: client processes -> proxy (coordination) -> storage servers (replicas).
All modules import each other through the absolute package name ``distributed_fs``,
so the code works both when ``main.py`` is run as a script and when the package is
imported with ``src/`` on ``sys.path``.
"""
