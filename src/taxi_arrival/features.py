"""Past-only sequence features for the frozen prefix transformer."""
import numpy as np

from .contracts import check_minute


def prefix_tokens(elapsed_seconds, observed_xy_metres, destination_xy_metres, checkpoint_min, *, exploratory=False):
    """Return the frozen model's nine by six padded tokens and a validity mask.

    The destination is a separate supplied input. Every GPS point in the
    observed arrays must have arrived by this forecast checkpoint.
    """
    check_minute(checkpoint_min, exploratory)
    times = np.asarray(elapsed_seconds, dtype=float)
    xy = np.asarray(observed_xy_metres, dtype=float)
    destination = np.asarray(destination_xy_metres, dtype=float)
    if times.ndim != 1 or xy.shape != (len(times), 2) or destination.shape != (2,):
        raise ValueError("Expected elapsed seconds, aligned projected GPS and one projected destination")
    if not (np.isfinite(times).all() and np.isfinite(xy).all() and np.isfinite(destination).all()):
        raise ValueError("Times and projected coordinates must be finite")
    if not len(times) or times[0] != 0 or times[-1] > checkpoint_min * 60 or (np.diff(times) <= 0).any():
        raise ValueError("Expected increasing observed times from start through the checkpoint")

    grid = np.arange(0, checkpoint_min * 60 + 1, 60)
    indices = np.searchsorted(times, grid, side="right") - 1
    age = grid - times[indices]
    if age.max() > 90 or len(np.unique(indices)) < 3:
        raise ValueError("Insufficient past-only prefix support")

    axis = destination - xy[0]
    axis /= max(np.linalg.norm(axis), 1)
    perpendicular = np.array([-axis[1], axis[0]])
    past = xy[indices]
    observed_times = times[indices]
    differences = np.diff(observed_times)
    distance = np.linalg.norm(np.diff(past, axis=0), axis=1)
    speed = np.r_[0.0, np.divide(3.6 * distance, differences,
                                 out=np.zeros_like(distance), where=differences > 0)]
    relative = (past - xy[0]) / 1000
    tokens = np.column_stack([
        relative @ axis, relative @ perpendicular,
        np.linalg.norm(destination - past, axis=1) / 1000,
        speed, age, observed_times / 60,
    ])
    padded = np.zeros((9, 6), dtype=np.float32)
    padded[:len(tokens)] = tokens
    return padded, np.arange(9) < len(tokens)
