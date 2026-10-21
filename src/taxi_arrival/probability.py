"""Finite remaining-time distributions, matching the foundation notebook."""
from dataclasses import dataclass
import math


@dataclass(frozen=True)
class ArrivalDistribution:
    """Nonnegative time atoms in minutes and normalized probability masses.

    This object represents the raw finite CDF. A separately fitted event
    calibrator may adjust a particular deadline probability; it does not
    transform this object into a calibrated joint route/time distribution.
    """

    times: tuple[float, ...]
    masses: tuple[float, ...]

    def __post_init__(self):
        if not self.times or len(self.times) != len(self.masses):
            raise ValueError('Provide one probability mass per time atom')
        if any(not math.isfinite(x) or x < 0 for x in (*self.times, *self.masses)):
            raise ValueError('Times and masses must be finite and nonnegative')
        if not math.isclose(sum(self.masses), 1.0, abs_tol=1e-6):
            raise ValueError('Probability masses must sum to one')

    def cdf(self, deadline_min: float) -> float:
        """P(T <= deadline): exact summation for this finite distribution."""
        if not math.isfinite(deadline_min):
            raise ValueError('Deadline must be finite')
        return float(sum(w for t, w in zip(self.times, self.masses) if t <= deadline_min))
