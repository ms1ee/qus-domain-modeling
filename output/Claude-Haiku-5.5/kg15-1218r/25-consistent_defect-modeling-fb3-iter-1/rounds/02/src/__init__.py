"""Application of Markov chains in infectious disease dynamics models.

Package layout:
    models/            compartmental (SI, SIR, SEIR, isolation SEIR) and spatial Brownian models
    data_processing.py Hubei COVID-19 data loading, column matching and preprocessing
    parameter_estimation.py  SIR / SEIR parameter fitting
    model_evaluation.py      prediction errors, sensitivity, latent-period comparison
    visualization.py   matplotlib figures
    report.py          analysis summary writer
    config.py          default parameters, directory layout, JSON configuration
    main.py            program entry point
"""
