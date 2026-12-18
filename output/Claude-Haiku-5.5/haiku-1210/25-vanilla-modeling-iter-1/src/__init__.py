"""Source package for the epidemic modelling project.

Modules:
    config                      - paths, default experiment parameters, JSON/text helpers
    parameter_validator         - anomaly detection for model parameters
    models                      - SI, SIR, SEIR, isolation SEIR and spatial Brownian models
    data_processing             - Excel loading, column matching, daily S/E/I/R series
    parameter_estimation        - least-squares fitting of SI, SIR and SEIR models
    model_evaluation            - MSE/MAE comparison, sensitivity and latent-period analysis
    visualization               - matplotlib figures and animation frames
    report                      - analysis summary report
    main                        - command line entry point
"""
