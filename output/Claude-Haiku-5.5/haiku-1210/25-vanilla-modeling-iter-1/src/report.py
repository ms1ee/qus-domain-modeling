"""Analysis summary report (output/reports/analysis_summary.txt)."""

import math

import numpy as np

from config import write_text_lines


class AnalysisReport:
    """Collects titled sections and conclusions and writes them as plain text."""

    def __init__(self, file_path):
        self.filePath = file_path
        self.conclusions = ""
        self._sections = []

    def add_section(self, title, lines):
        self._sections.append((title, list(lines)))

    def set_conclusions(self, text):
        self.conclusions = text

    def write(self):
        lines = ["Analysis summary: Markov chain epidemic models and Brownian motion optimisation",
                 "=" * 84]
        for title, body in self._sections:
            lines += ["", title, "-" * len(title)]
            lines += body if body else ["(no data)"]
        lines += ["", "Conclusions", "-----------", self.conclusions or "(none)"]
        write_text_lines(self.filePath, lines)
        return self.filePath


def _fmt_pct(value):
    return "n/a" if value is None or math.isnan(value) else f"{value:.1%}"


def build_analysis_report(context, path):
    """Assemble the summary from the results collected by main.py.

    context keys (all optional): data, comparison, sensitivity, isolation,
    spatial, latent.
    """
    report = AnalysisReport(path)
    conclusions = []

    data = context.get("data")
    if data:
        fits = data["fits"]
        lines = [f"Real data: {data['rows']} daily records; column matching accuracy "
                 f"{data['accuracy']:.0%}"]
        best_name, best_rmse = None, float("inf")
        for name, fit in fits.items():
            rmse_i = fit.rmse.get("I", float("nan"))
            mean_i = float(np.mean(np.abs(fit.observations["I"]))) or 1.0
            lines.append(f"{name}: RMSE(I) = {rmse_i:,.1f} ({rmse_i / mean_i:.1%} of mean observed I)")
            if not math.isnan(rmse_i) and rmse_i < best_rmse:
                best_name, best_rmse = name, rmse_i
        report.add_section("1. Model fit assessment", lines)
        if best_name:
            conclusions.append(f"The {best_name} model fits the active-case series best "
                               f"(lowest RMSE of I).")

        est = []
        for name, fit in fits.items():
            params = ", ".join(f"{k} = {v:.4g}" for k, v in fit.parameters.items())
            est.append(f"{name}: {params}")
        report.add_section("2. Parameter estimation", est)

    comparison = context.get("comparison")
    if comparison:
        lines = [f"{row['model']:<6} {row['variable']:<4} MSE = {row['mse']:.4g}  "
                 f"MAE = {row['mae']:.4g}" for row in comparison]
        report.add_section("3. Prediction accuracy (MSE / MAE)", lines)
        for variable in sorted({row["variable"] for row in comparison}):
            best = min((r for r in comparison if r["variable"] == variable), key=lambda r: r["mse"])
            conclusions.append(f"For {variable}, {best['model']} has the lowest prediction MSE.")

    sensitivity = context.get("sensitivity")
    if sensitivity:
        lines = []
        names = sorted({row["parameter_name"] for row in sensitivity})
        ranking = []
        for name in names:
            values = [abs(r["elasticity"]) for r in sensitivity
                      if r["parameter_name"] == name and not math.isnan(r["elasticity"])]
            if values:
                ranking.append((max(values), name))
                lines.append(f"{name}: max |elasticity of peak infected| = {max(values):.3f}")
        report.add_section("4. Sensitivity analysis (SEIR)", lines)
        if ranking:
            ranking.sort(reverse=True)
            conclusions.append(f"Peak infection is most sensitive to '{ranking[0][1]}'.")

    isolation = context.get("isolation")
    if isolation:
        base = isolation["baseline"]
        iso = isolation["isolated"]
        reduction = 1.0 - iso["peak_infected"] / base["peak_infected"] if base["peak_infected"] else float("nan")
        lines = [f"Peak infected without isolation: {base['peak_infected']:,.1f} (day {base['peak_day']:.0f})",
                 f"Peak infected with isolation:    {iso['peak_infected']:,.1f} (day {iso['peak_day']:.0f})",
                 f"Reduction of peak infected: {_fmt_pct(reduction)}"]
        report.add_section("5. Isolation measures (seven-state model)", lines)
        if not math.isnan(reduction):
            conclusions.append(f"Isolation measures reduce the peak infected count by {reduction:.1%}.")

    spatial = context.get("spatial")
    if spatial:
        lines = [f"{name}: peak infected = {m['peak_infected']:.1f} (day {m['peak_day']:.0f}), "
                 f"final recovered = {m['final_recovered']:.0f}" for name, m in spatial.items()]
        report.add_section("6. Spatial Brownian-motion model", lines)
        if "no_isolation" in spatial and "full_isolation" in spatial:
            base = spatial["no_isolation"]["peak_infected"]
            full = spatial["full_isolation"]["peak_infected"]
            if base > 0:
                conclusions.append(f"Full isolation lowers the spatial peak infected count by "
                                   f"{1.0 - full / base:.1%}.")

    latent = context.get("latent")
    if latent:
        without = latent["without_latent_infectiousness"]
        with_latent = latent["with_latent_infectiousness"]
        lines = [f"Peak infected without latent infectiousness: {without['peak_infected']:,.1f}",
                 f"Peak infected with latent infectiousness:    {with_latent['peak_infected']:,.1f}"]
        report.add_section("7. Infectiousness during the incubation period", lines)
        conclusions.append("Allowing transmission during the incubation period increases the "
                           "epidemic peak." if with_latent["peak_infected"] > without["peak_infected"]
                           else "Transmission during the incubation period does not raise the peak.")

    report.set_conclusions("\n".join(f"- {c}" for c in conclusions) if conclusions
                           else "No conclusions could be drawn from the available results.")
    report.write()
    return path
