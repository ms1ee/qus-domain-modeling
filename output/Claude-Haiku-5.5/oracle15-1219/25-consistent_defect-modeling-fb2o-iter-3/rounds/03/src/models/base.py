"""Common base class for the compartmental epidemic models."""

from utils import rk4_integrate, steps_per_day


class EpidemicModel:
    """Holds population size, simulation horizon and time step.

    Attributes:
        name: model label, e.g. "SIR".
        N: total population.
        days: number of simulated days (output arrays have days + 1 samples).
        dt: time step in days, 0 < dt <= 1.
    """

    def __init__(self, name, population_size, simulation_days, time_step):
        self.name = str(name)
        self.N = int(round(float(population_size)))
        self.days = int(round(float(simulation_days)))
        self.dt = float(time_step)
        steps_per_day(self.dt)  # raises ValueError for an invalid time step

    def _integrate(self, rhs, y0):
        """Integrate the model ODE system on the daily output grid."""
        return rk4_integrate(rhs, y0, self.days, self.dt)

    def run_simulation(self):
        """Run the model; implemented by subclasses."""
        raise NotImplementedError("subclasses must implement run_simulation()")
