"""Dataclass holding the core parameters defined in the PRD."""

from dataclasses import asdict, dataclass


@dataclass
class ModelParameters:
    """Core epidemiological parameters with the PRD default values."""

    population_size: int = 10000
    beta: float = 0.03
    gamma: float = 0.1
    sigma: float = 0.1
    contact_rate: float = 20.0
    isolation_rate: float = 0.000001
    hospitalization_rate: float = 0.13
    recovery_rate_isolated: float = 0.007

    def to_seir_config(self):
        """Configuration dictionary for SEIRModel (PRD SEIR setting)."""
        return {
            "N": self.population_size,
            "beta": self.beta,
            "sigma": self.sigma,
            "gamma": self.gamma,
            "contact_rate": self.contact_rate,
            "S0": self.population_size - 1,
            "E0": 0,
            "I0": 1,
            "R0": 0,
            "days": 160,
            "dt": 1.0,
            "include_latent_infectiousness": False,
            "latent_infectiousness": 0.5,
        }

    def to_isolation_config(self):
        """Keys of the isolation SEIR configuration that come from these parameters."""
        return {
            "q": self.isolation_rate,
            "deltaI": self.hospitalization_rate,
            "gammaI": self.recovery_rate_isolated,
        }

    def to_dict(self):
        """Plain dictionary representation."""
        return asdict(self)
