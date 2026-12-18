"""Writer for the analysis summary report."""

import os


class ReportDocument:
    """A plain-text report made of titled sections."""

    def __init__(self, path, title):
        self.path = path
        self.title = title

    def write(self, sections):
        """Write sections, given as a list of (heading, lines) pairs. Returns the path."""
        lines = [self.title, "=" * len(self.title), ""]
        for heading, body in sections:
            lines.append(heading)
            lines.append("-" * len(heading))
            lines.extend(body if body else ["(no data)"])
            lines.append("")
        os.makedirs(os.path.dirname(os.path.abspath(self.path)), exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        return self.path
