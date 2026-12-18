"""Simplified distributed file system: client -> proxy -> storage servers.

Modules inside this package import each other through the absolute package
name ``distributed_fs``, so the package works both when ``main.py`` is run as a
script and when ``distributed_fs`` is imported with ``src/`` on ``sys.path``.
"""
