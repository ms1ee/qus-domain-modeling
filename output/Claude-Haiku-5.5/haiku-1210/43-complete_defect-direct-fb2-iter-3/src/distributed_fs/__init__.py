"""Simplified distributed file system package (standard library only).

Modules import each other through the absolute package path ``distributed_fs.<module>``,
so the package works both when ``src/distributed_fs/main.py`` is run as a script and when
``src/`` is placed on ``sys.path`` and the package is imported.
"""
