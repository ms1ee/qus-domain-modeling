"""Application of Markov chains in infectious disease dynamics models.

Package layout:
    models/            Compartmental (SI, SIR, SEIR, isolation SEIR) and spatial agent models
    data_processing.py Excel loading, field matching, and compartment preprocessing
    parameter_estimation.py  Parameter fitting for SI, SIR and SEIR models
    model_evaluation.py      Prediction errors, sensitivity and latent-period studies
    visualization.py   Matplotlib figure generation
    reporting.py       Text and CSV result writers
    validation.py      Parameter, time-step and data validation helpers
    config.py          Default configuration and JSON configuration handling
    main.py            Command-line entry point running the full pipeline
"""
