"""Contract for the common NAV Notebook and its editable synthetic example."""

import contextlib
import importlib.util
import io
import json
import math
from pathlib import Path
import unittest


NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "nav_intercept.ipynb"


class NavNotebookTests(unittest.TestCase):
    def setUp(self):
        self.notebook = json.loads(NOTEBOOK.read_text(encoding="utf-8"))
        self.cells = [cell for cell in self.notebook["cells"] if cell["cell_type"] == "code"]

    def test_one_input_cell_and_clean_sources(self):
        self.assertEqual(self.notebook["metadata"]["kernelspec"]["name"], "python3")
        parameters = [c for c in self.cells if "parameters" in c["metadata"].get("tags", [])]
        self.assertEqual(parameters, [self.cells[0]])
        inputs = {}
        exec("".join(parameters[0]["source"]), inputs)
        for key in ("start_deg", "end_deg", "current_deg", "tas_kt", "wind_from_deg_true",
                    "wind_speed_kt", "cut_angle_deg", "extend_course"):
            self.assertIn(key, inputs)
        self.assertIs(inputs["extend_course"], False)
        for index, cell in enumerate(self.cells):
            self.assertIsNone(cell["execution_count"])
            self.assertEqual(cell["outputs"], [])
            compile("".join(cell["source"]), f"nav-cell-{index}", "exec")

    @unittest.skipUnless(importlib.util.find_spec("matplotlib"), "requires Notebook plotting")
    def test_run_all_and_change_parameters(self):
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt

        for overrides in ({}, dict(
            start_deg=(0, 0), end_deg=(0.01, 0), current_deg=(0.02, 0.01),
            tas_kt=120, wind_from_deg_true=270, wind_speed_kt=20,
            cut_angle_deg=-90, extend_course=True,
        )):
            namespace = {}
            output = io.StringIO()
            with self.subTest(overrides=overrides), contextlib.redirect_stdout(output):
                try:
                    for index, cell in enumerate(self.cells):
                        exec("".join(cell["source"]), namespace)
                        if index == 0:
                            namespace.update(overrides)
                    ax = namespace["figure"].axes[0]
                    labels = ax.get_legend_handles_labels()[1]
                    for label in ("Reference leg", "Cut start", "Cut track", "Intercept"):
                        self.assertIn(label, labels)
                    self.assertEqual("Extension" in labels, bool(overrides))
                    self.assertEqual(ax.get_aspect(), 1)
                    self.assertAlmostEqual(ax.lines[-1].get_xdata()[-1], namespace["intercept"][0])
                    self.assertAlmostEqual(ax.lines[-1].get_ydata()[-1], namespace["intercept"][1])
                    if overrides:
                        self.assertIn("GS 100.00 kt", output.getvalue())
                        self.assertAlmostEqual(namespace["triangle"].desired_track_true_rad, 1.5 * math.pi)
                        self.assertAlmostEqual(namespace["cut"].intercept.latitude_deg, 0.02)
                    else:
                        self.assertIn("107.1 秒", output.getvalue())
                finally:
                    plt.close("all")
