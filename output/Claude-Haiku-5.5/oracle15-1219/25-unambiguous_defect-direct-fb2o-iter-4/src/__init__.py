"""Application of Markov chains in infectious disease dynamics models.

Package layout:
    models/            compartment models (SI, SIR, SEIR, isolation SEIR, spatial)
    data_processing.py Excel loading, cleaning and compartment derivation
    parameter_estimation.py least-squares fitting of SI, SIR and SEIR models
    model_evaluation.py prediction metrics, sensitivity and comparison studies
    visualization.py   matplotlib figure generation (Agg backend)
    data_management.py JSON I/O, validation, backups and text output helpers
    config.py          paths and default parameters
    main.py            command line entry point
"""
