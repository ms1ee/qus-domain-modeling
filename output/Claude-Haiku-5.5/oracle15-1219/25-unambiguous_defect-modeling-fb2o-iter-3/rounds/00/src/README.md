# Source code

Package layout (run everything from the project root with `python src/main.py`):

- `config.py` – paths, default parameter sets, JSON configuration load/save.
- `models/` – `si_model.py`, `sir_model.py`, `seir_model.py`,
  `isolation_seir_model.py`, `spatial_brownian_model.py`, shared helpers in `base_model.py`.
- `data_processing.py` – Excel loading, column-name matching with logs, cleaning,
  daily S/E/I/R derivation and text output.
- `parameter_estimation.py` – least-squares fitting of SI, SIR and SEIR models.
- `model_evaluation.py` – MSE/MAE comparison, sensitivity analysis, latent-period comparison.
- `validation.py` – input integrity, parameter validity and result consistency checks.
- `visualization.py` – matplotlib figures and spatial animation frames.
- `reporting.py` – analysis summary report.

Required input: `data/epidemic_data.xlsx`. Dependencies: numpy, scipy, pandas,
openpyxl, matplotlib.
