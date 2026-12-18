"""Application of Markov chains in infectious disease dynamics and Brownian motion.

Package layout:
    config.py                  project paths and shared constants
    io_utils.py                file storage helpers (txt, csv, json, backups)
    data_validation.py         input integrity and result consistency checks
    data_processing.py         Hubei COVID-19 data loading and compartment computation
    parameter_estimation.py    SIR / SEIR parameter fitting
    model_evaluation.py        MSE/MAE, sensitivity and latent-period studies
    visualization.py           matplotlib figures and spatial animation frames
    report.py                  analysis summary report
    main.py                    main program entry point
    models/                    SI, SIR, SEIR, isolation SEIR and spatial Brownian models
"""
