"""Application of Markov chains in infectious disease dynamics with Brownian motion.

Package layout:
    models/            compartmental and spatial epidemic models
    validation.py      parameter and data validation utilities
    data_processing.py real-data loading, column matching and preprocessing
    parameter_estimation.py  SI / SIR / SEIR fitting
    model_evaluation.py      prediction errors, sensitivity, latent-period study
    visualization.py   matplotlib figures
    config_manager.py  paths and JSON configuration I/O
    reporting.py       analysis summary report
    main.py            program entry point
"""
