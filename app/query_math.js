"use strict";

const QueryMath = (() => {
  function cdf(atoms, masses, cutoff) {
    return atoms.reduce((sum, time, i) => time <= cutoff ? sum + masses[i] : sum, 0);
  }

  function calibrate(value, [x, y]) {
    const upper = x.findIndex((knot) => value <= knot);
    if (upper === -1) return y.at(-1);
    if (upper === 0) return y[0];
    const weight = (value - x[upper - 1]) / (x[upper] - x[upper - 1]);
    return y[upper - 1] + weight * (y[upper] - y[upper - 1]);
  }

  function probabilityAt(block, index, raw, mode, deadline, grid) {
    if (mode === "calibrated") return block.p[index];
    if (mode !== "research") return raw;
    if (!Number.isFinite(deadline) || deadline < grid[0] || deadline > grid.at(-1)) {
      throw new RangeError("Deadline is outside the fitted research grid");
    }
    return calibrate(deadline, [grid, block.research[index]]);
  }

  function query({ids, block, masses, elapsed, deadline, mode, minimum, tolerance, grid}) {
    if (mode === "calibrated" && deadline !== 13) throw new Error("The fitted event ends at minute 13");
    return ids.map((id, i) => {
      const raw = cdf(block.a[i], masses, deadline - elapsed);
      return {id, raw, probability: probabilityAt(block, i, raw, mode, deadline, grid)};
    }).filter((row) => row.probability >= minimum - tolerance)
      .sort((a, b) => b.probability - a.probability || (a.id < b.id ? -1 : Number(a.id > b.id)));
  }

  function arrivalCount(probabilities) {
    if (!probabilities.length || probabilities.some((p) => !Number.isFinite(p) || p < 0 || p > 1)) {
      throw new RangeError("Supply at least one valid arrival probability");
    }
    let mass = [1];
    for (const p of probabilities) {
      const next = Array(mass.length + 1).fill(0);
      mass.forEach((value, k) => {
        next[k] += value * (1 - p);
        next[k + 1] += value * p;
      });
      mass = next;
    }
    const expectation = probabilities.reduce((a, b) => a + b, 0);
    return {mass, expectation, all: [Math.max(0, expectation - (probabilities.length - 1)), Math.min(...probabilities)],
      any: [Math.max(...probabilities), Math.min(1, expectation)]};
  }

  return {cdf, calibrate, probabilityAt, query, arrivalCount};
})();

if (typeof module !== "undefined") module.exports = QueryMath;
