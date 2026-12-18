"""JSON configuration handling and data backup utilities."""

from __future__ import annotations

import copy
import datetime
import json
import logging
import os
import shutil
from typing import Optional

from models.si_model import DEFAULT_CONFIG as SI_DEFAULTS
from models.sir_model import DEFAULT_CONFIG as SIR_DEFAULTS
from models.seir_model import DEFAULT_CONFIG as SEIR_DEFAULTS
from models.isolation_seir_model import DEFAULT_CONFIG as ISOLATION_DEFAULTS
from models.spatial_brownian_model import DEFAULT_CONFIG as SPATIAL_DEFAULTS
from reporting import ensure_parent_dir

logger = logging.getLogger(__name__)

SECTION_DEFAULTS = {
    "SI": SI_DEFAULTS,
    "SIR": SIR_DEFAULTS,
    "SEIR": SEIR_DEFAULTS,
    "ISOLATION": ISOLATION_DEFAULTS,
    "SPATIAL": SPATIAL_DEFAULTS,
    "DATA": {"population": 58500000, "latent_days": 5},
}


def default_configuration() -> dict:
    """Return a deep copy of all default model configurations."""
    return copy.deepcopy(SECTION_DEFAULTS)


def load_configuration(path: Optional[str]) -> dict:
    """Load configuration sections from a JSON file, merged over the defaults.

    Missing or malformed files fall back to the defaults with a logged message.
    """
    cfg = default_configuration()
    if not path or not os.path.isfile(path):
        logger.info("Configuration file %s not found; using defaults", path)
        return cfg
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("Cannot read configuration %s: %s; using defaults", path, exc)
        return cfg
    if not isinstance(data, dict):
        logger.error("Configuration root must be an object; using defaults")
        return cfg
    for section, values in data.items():
        if section in cfg and isinstance(values, dict):
            cfg[section].update(values)
        else:
            logger.warning("Ignoring unknown configuration section %r", section)
    return cfg


def save_configuration(path: str, cfg: dict) -> str:
    """Write configuration to a JSON file."""
    ensure_parent_dir(path)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(cfg, handle, indent=2, ensure_ascii=False)
    return path


def backup_file(path: str, backup_dir: str) -> Optional[str]:
    """Copy ``path`` into ``backup_dir`` with a timestamp suffix.

    Returns:
        The backup path, or None if the source does not exist.
    """
    if not os.path.isfile(path):
        return None
    os.makedirs(backup_dir, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    name, ext = os.path.splitext(os.path.basename(path))
    target = os.path.join(backup_dir, f"{name}_{stamp}{ext}")
    shutil.copy2(path, target)
    return target
