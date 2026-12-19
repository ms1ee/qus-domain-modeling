"""Infectious disease model implementations.

Sub-modules:
    si_model                  - SI (Susceptible-Infectious) model
    sir_model                 - SIR (Susceptible-Infectious-Recovered) model
    seir_model                - SEIR (Susceptible-Exposed-Infectious-Recovered) model
    isolation_seir_model      - seven-compartment SEIR model with isolation and hospitalisation
    spatial_brownian_model    - SEIR-type model with Brownian motion on a 2D grid
    parameters                - dataclass of the core PRD parameters
    validation                - parameter validation helpers
    common                    - shared numerical helpers
"""
