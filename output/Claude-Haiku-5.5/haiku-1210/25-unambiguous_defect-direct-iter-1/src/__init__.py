"""Application of Markov chains and Brownian motion in infectious disease models.

Package layout:
    models/              classic and extended epidemic models (SI, SIR, SEIR, isolation, spatial)
    data_processing.py   Hubei COVID-19 data loading, field matching and preprocessing
    parameter_estimation.py  least-squares fitting of SI / SIR / SEIR models
    model_evaluation.py  prediction error metrics, sensitivity and latent-period studies
    visualization.py     matplotlib figures (Agg backend)
    validation.py        input integrity, parameter validity and result consistency checks
    config.py            project paths, default parameters and JSON configuration helpers
    main.py              command-line entry point that runs the whole pipeline
"""
