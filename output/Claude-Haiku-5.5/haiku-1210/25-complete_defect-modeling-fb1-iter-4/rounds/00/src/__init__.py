"""Markov chain infectious disease models and Brownian motion spatial spread.

Package layout:
    config.py                    paths, configuration JSON I/O, shared constants
    models/                      SI, SIR, SEIR, isolation SEIR and spatial models
    data_processing.py           Excel loading and daily compartment preprocessing
    validation.py                data integrity, parameter and result checks
    parameter_estimation.py      least-squares fitting of SIR and SEIR models
    model_evaluation.py          prediction errors, sensitivity, latent period study
    visualization.py             matplotlib figures and spatial animation frames
    report.py                    analysis summary report
    main.py                      program entry point
"""
