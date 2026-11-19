"""Versioned monotone deadline maps for the frozen Xi'an forecast distribution."""
from dataclasses import dataclass
import json
import math

import numpy as np
from sklearn.isotonic import IsotonicRegression

from ..baseline import MODEL_VERSION, XIAN_CITY
from ..contracts import CHECKPOINTS


DEADLINES = (10, 13, 16, 20, 25, 30, 40)
CURVE_VERSION = "xian-prefix-63810-deadline-v2"


def cdf_grid(atoms, masses, checkpoint, deadlines):
    return ((atoms[:, None, :] <= (np.asarray(deadlines)[None, :, None] - checkpoint)) * masses).sum(axis=2)


def fit_knots(raw, observed):
    model = IsotonicRegression(out_of_bounds="clip").fit(raw.ravel(), observed.ravel())
    return model.X_thresholds_.tolist(), model.y_thresholds_.tolist()


def project_rows(values):
    """Equal-weight isotonic least squares via the min-max formula."""
    count = values.shape[1]
    result = np.full_like(values, -np.inf)
    for first in range(count):
        averages = np.cumsum(values[:, first:], axis=1) / np.arange(1, count - first + 1)
        suffix_min = np.minimum.accumulate(averages[:, ::-1], axis=1)[:, ::-1]
        result[:, first:] = np.maximum(result[:, first:], suffix_min)
    return np.clip(result, 0, 1)


@dataclass(frozen=True)
class DeadlineCurve:
    knots: dict

    @classmethod
    def load(cls, path):
        data = json.loads(path.read_text(encoding="utf-8"))
        if (data["version"] != CURVE_VERSION or data["city"] != XIAN_CITY
                or data["model"] != MODEL_VERSION or tuple(data["deadlines"]) != DEADLINES):
            raise ValueError("Deadline curve does not match the frozen Xi'an forecast contract")
        knots = {int(key): value for key, value in data["knots"].items()}
        if set(knots) != set(CHECKPOINTS) or any(len(row) != len(DEADLINES) for row in knots.values()):
            raise ValueError("Missing checkpoint or deadline calibration")
        for row in knots.values():
            for x, y in row:
                if (not x or len(x) != len(y) or not all(math.isfinite(v) and 0 <= v <= 1 for v in (*x, *y))
                        or np.any(np.diff(x) <= 0) or np.any(np.diff(y) < 0)):
                    raise ValueError("Invalid isotonic knots")
        return cls(knots)

    def payload(self):
        return {"version": CURVE_VERSION, "city": XIAN_CITY, "model": MODEL_VERSION,
                "deadlines": DEADLINES, "knots": self.knots}

    def grid(self, atoms, masses, checkpoint):
        raw = cdf_grid(atoms, masses, checkpoint, DEADLINES)
        values = np.column_stack([np.interp(raw[:, i], *knots) for i, knots in enumerate(self.knots[checkpoint])])
        return project_rows(values)

    @staticmethod
    def at(grid, deadline):
        if not math.isfinite(deadline) or not DEADLINES[0] <= deadline <= DEADLINES[-1]:
            raise ValueError(f"Research calibration supports elapsed deadlines {DEADLINES[0]}–{DEADLINES[-1]} minutes")
        upper = np.searchsorted(DEADLINES, deadline)
        if DEADLINES[upper] == deadline:
            return grid[:, upper]
        left, right = DEADLINES[upper - 1], DEADLINES[upper]
        fraction = (deadline - left) / (right - left)
        return (1 - fraction) * grid[:, upper - 1] + fraction * grid[:, upper]
