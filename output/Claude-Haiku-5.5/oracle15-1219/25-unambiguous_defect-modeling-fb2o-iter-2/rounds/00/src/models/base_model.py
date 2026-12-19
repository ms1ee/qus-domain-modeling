"""Common base class for all epidemic models."""


class Model:
    """Base class holding the attributes shared by every model.

    Attributes:
        name: human-readable model name.
        population_size: total population N.
        simulation_days: number of simulated days.
    """

    def __init__(self, name, population_size, simulation_days):
        self.name = name
        self.population_size = population_size
        self.simulation_days = simulation_days

    def __repr__(self):
        return (f"{self.__class__.__name__}(name={self.name!r}, "
                f"population_size={self.population_size}, "
                f"simulation_days={self.simulation_days})")
