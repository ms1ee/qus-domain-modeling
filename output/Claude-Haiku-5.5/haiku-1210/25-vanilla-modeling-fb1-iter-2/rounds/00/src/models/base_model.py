"""Common base class and configuration helpers for infectious disease models."""
import copy


class InfectiousDiseaseModel:
    """Base class holding the name, population and simulation horizon of a model."""

    def __init__(self, name, population, simulation_days):
        self.name = name
        self.population = population
        self.simulation_days = simulation_days

    @property
    def N(self):
        """Total population."""
        return self.population

    def run_simulation(self):
        """Run the simulation and return a dictionary of result arrays."""
        raise NotImplementedError("subclasses must implement run_simulation")


def merge_config(defaults, config):
    """Merge a user configuration over a set of default values.

    Raises ValueError if the configuration is neither None nor a dictionary.
    """
    if config is None:
        return copy.deepcopy(defaults)
    if not isinstance(config, dict):
        raise ValueError(f"configuration must be a dict or None, got {type(config).__name__}")
    merged = copy.deepcopy(defaults)
    merged.update(config)
    return merged
