"""Application of Markov chains in infectious disease models with Brownian motion.

The package is organised as follows:

* ``models``            - SI, SIR, SEIR, isolation SEIR and spatial Brownian models
* ``data_processing``   - Hubei COVID-19 Excel loading, column matching, S/E/I/R preprocessing
* ``parameter_estimation`` - fitting of SI/SIR/SEIR parameters with error estimates
* ``model_evaluation``  - prediction errors, model comparison, sensitivity, latent-period study
* ``visualization``     - matplotlib figures
* ``validation``        - input, parameter, result and abnormal-data checks
* ``reporting``         - analysis summary report
* ``config``            - default configuration, JSON handling, output paths
* ``main``              - command-line entry point
"""
