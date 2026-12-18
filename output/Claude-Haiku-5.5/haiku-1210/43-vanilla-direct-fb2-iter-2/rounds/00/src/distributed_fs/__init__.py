"""Simplified distributed file system (client - proxy - storage servers).

Standard library only. Modules import each other through the absolute
``distributed_fs.<module>`` path so the package works both when
``src/distributed_fs/main.py`` is run as a script and when ``src/`` is on
``sys.path`` and the package is imported.
"""
