"""Application of Markov chains and Brownian motion to infectious disease models.

Package layout:
    config.py              project paths, default parameters and JSON config I/O
    models/                deterministic and spatial epidemic models
    data_processing.py     loading, checking and preprocessing of real data
    parameter_estimation.py  SIR / SEIR parameter fitting
    model_evaluation.py    error metrics, sensitivity and latent-period analysis
    visualization.py       matplotlib figures
    report.py              text / CSV report writers and consistency checks
    main.py                command line entry point
"""
