"""Simplified distributed file system (client - proxy - storage server).

Modules import each other through the absolute ``distributed_fs.<module>``
path, so the package works both when ``main.py`` is run as a script and when
``src/`` is placed on ``sys.path`` and the package is imported.
"""
