"""Application of Markov chains in infectious disease models with Brownian motion.

Package layout:
    models/            compartmental and spatial epidemic models
    data_processing.py Hubei COVID-19 data loading and preprocessing
    validation.py      data integrity, parameter and consistency checks
    config_io.py       JSON configuration handling
    parameter_estimation.py  least-squares fitting of SI / SIR / SEIR models
    model_evaluation.py      prediction errors, sensitivity, latent-period study
    visualization.py   matplotlib figures
    reporting.py       text / CSV result files and the analysis report
    main.py            command-line entry point
"""
