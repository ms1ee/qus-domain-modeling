"""Simplified distributed file system package.

Modules import each other through the absolute package path
``distributed_fs.<module>``, so the package works both when
``src/distributed_fs/main.py`` is run as a script and when ``src/`` is on
``sys.path`` and the package is imported.
"""
