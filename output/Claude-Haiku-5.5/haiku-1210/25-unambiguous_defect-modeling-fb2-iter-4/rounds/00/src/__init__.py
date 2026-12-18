"""Application of Markov chains and Brownian motion in infectious disease models.

Package layout:
    config.py                 - project paths, default parameters, JSON configuration
    models/                   - SI, SIR, SEIR, isolation SEIR and spatial Brownian models
    data_processing.py        - loading, column matching and preprocessing of real data
    validation.py             - data integrity, parameter and result consistency checks
    parameter_estimation.py   - SIR / SEIR parameter fitting
    model_evaluation.py       - prediction errors, sensitivity, latent-period study
    visualization.py          - matplotlib figures and animation frames
    report.py                 - analysis summary report
    main.py                   - command-line entry point
"""
