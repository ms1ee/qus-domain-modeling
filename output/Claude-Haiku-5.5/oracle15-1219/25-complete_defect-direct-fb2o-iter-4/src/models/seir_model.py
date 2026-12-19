"""SEIR (Susceptible-Exposed-Infectious-Recovered) model as a Markov chain.

The model is a discrete-time Markov chain with one step per day. Per-day
transition probabilities are

    p_SE = beta * I(t) / N    (susceptible -> exposed)
    p_EI = sigma              (exposed -> infectious)
    p_IR = gamma              (infectious -> recovered)

The compartment counts are the expected values of the chain. All transitions
of day t use the counts of day t (simultaneous update), so the total
population S + E + I + R stays equal to N.

``eps`` (config key ``latent_infectiousness``) controls transmission during
the incubation period; the default 0 gives the standard SEIR model.

Running this module directly simulates the PRD's SEIR configuration and
saves the multi-state time series plot as ``SEIR_model_result.png``.
"""

from pathlib import Path

import numpy as np

from models.base import merge_config
from validation import (check_days, check_nonnegative, check_population,
                        check_positive)

DEFAULT_CONFIG = {
    "N": 10000,
    "beta": 0.03,
    "sigma": 0.1,
    "gamma": 0.1,
    "E0": 0,
    "I0": 1,
    "R0": 0,
    "S0": None,
    "days": 160,
    "latent_infectiousness": 0.0,
}

_PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_FIGURE_PATH = _PROJECT_ROOT / "output" / "images" / \
    "SEIR_model_result.png"


class SEIRModel:
    """Standard SEIR model implemented as a daily Markov chain."""

    def __init__(self, config=None):
        cfg = merge_config(DEFAULT_CONFIG, config)
        self.N = check_positive("N", cfg["N"])
        self.beta = check_nonnegative("beta", cfg["beta"])
        self.sigma = check_nonnegative("sigma", cfg["sigma"])
        self.gamma = check_positive("gamma", cfg["gamma"])
        self.E0 = check_nonnegative("E0", cfg["E0"])
        self.I0 = check_nonnegative("I0", cfg["I0"])
        self.R0 = check_nonnegative("R0", cfg["R0"])
        self.latent_infectiousness = check_nonnegative(
            "latent_infectiousness", cfg["latent_infectiousness"])
        if cfg.get("S0") is None:
            self.S0 = self.N - self.E0 - self.I0 - self.R0
        else:
            self.S0 = check_nonnegative("S0", cfg["S0"])
        check_population(self.N, {"S0": self.S0, "E0": self.E0,
                                  "I0": self.I0, "R0": self.R0})
        self.days = check_days(cfg["days"])
        self.R0_basic = self.beta / self.gamma

    def run_simulation(self):
        """Run the Markov chain for ``days`` steps.

        Returns a dict with "time", "S", "E", "I", "R" arrays (days 0..days)
        and the scalar "R0_basic" (= beta / gamma).
        """
        n_days = self.days
        s_arr = np.zeros(n_days + 1)
        e_arr = np.zeros(n_days + 1)
        i_arr = np.zeros(n_days + 1)
        r_arr = np.zeros(n_days + 1)
        s_arr[0] = self.S0
        e_arr[0] = self.E0
        i_arr[0] = self.I0
        r_arr[0] = self.R0
        for day in range(n_days):
            s_t, e_t = s_arr[day], e_arr[day]
            i_t, r_t = i_arr[day], r_arr[day]
            p_se = min(self.beta * (i_t + self.latent_infectiousness * e_t)
                       / self.N, 1.0)
            p_ei = min(self.sigma, 1.0)
            p_ir = min(self.gamma, 1.0)
            new_exposed = p_se * s_t
            new_infectious = p_ei * e_t
            new_recovered = p_ir * i_t
            s_arr[day + 1] = s_t - new_exposed
            e_arr[day + 1] = e_t + new_exposed - new_infectious
            i_arr[day + 1] = i_t + new_infectious - new_recovered
            r_arr[day + 1] = r_t + new_recovered
        return {
            "time": np.arange(n_days + 1, dtype=float),
            "S": s_arr,
            "E": e_arr,
            "I": i_arr,
            "R": r_arr,
            "R0_basic": float(self.R0_basic),
        }

    def plot_results(self, path=None, result=None):
        """Save the multi-state time series plot and return its path.

        If ``result`` is None the simulation is run first. The figure is
        written to output/images/SEIR_model_result.png by default.
        """
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        if result is None:
            result = self.run_simulation()
        target = Path(path) if path is not None else DEFAULT_FIGURE_PATH
        target.parent.mkdir(parents=True, exist_ok=True)
        fig, ax = plt.subplots(figsize=(9, 5))
        for state, color in (("S", "tab:blue"), ("E", "tab:orange"),
                             ("I", "tab:red"), ("R", "tab:green")):
            ax.plot(result["time"], result[state], label=state, color=color)
        ax.set(xlabel="Time (days)", ylabel="Population",
               title=f"SEIR model (beta={self.beta}, sigma={self.sigma}, "
                     f"gamma={self.gamma})")
        ax.legend()
        ax.grid(alpha=0.3)
        fig.tight_layout()
        fig.savefig(target, dpi=120)
        plt.close(fig)
        return target


if __name__ == "__main__":
    model = SEIRModel()
    model.plot_results()
