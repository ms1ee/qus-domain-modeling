"""Application of Markov chains in infectious disease dynamics with Brownian motion.

Package layout:
    models/              compartmental and spatial epidemic models
    data_processing.py   Hubei COVID-19 data loading, matching and preprocessing
    parameter_estimation.py  SIR / SEIR parameter fitting
    model_evaluation.py  prediction error, sensitivity, latent-period and isolation studies
    visualization.py     matplotlib figure generation
    report.py            analysis summary report
    config.py            paths, PRD default parameters, logging and JSON helpers
    main.py              program entry point
"""
