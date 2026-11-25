"""CPU inference and calibration for the pinned no-history prefix model."""
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import torch
from torch import nn

from .baseline import MODEL_VERSION, STEM
from .contracts import ForecastIdentity, IssuedForecast, check_minute
from .features import prefix_tokens
from .probability import ArrivalDistribution


class PrefixArrivalTransformer(nn.Module):
    """The notebook's frozen prefix model with the history branch disabled."""

    def __init__(self, config, context_width, quantile_count):
        super().__init__()
        width = config["hidden_dimension"]
        self.token_projection = nn.Linear(6, width)
        self.positions = nn.Parameter(torch.zeros(1, 9, width))
        layer = nn.TransformerEncoderLayer(
            width, config["attention_heads"], width * 2, dropout=config["dropout"],
            batch_first=True, activation="gelu",
        )
        self.temporal_encoder = nn.TransformerEncoder(
            layer, config["transformer_layers"], enable_nested_tensor=False,
        )
        self.context_projection = nn.Sequential(nn.Linear(context_width, width), nn.GELU())
        self.head = nn.Sequential(nn.Linear(width * 2, 64), nn.GELU(), nn.Linear(64, quantile_count))

    def forward(self, sequence, valid, context):
        encoded = self.temporal_encoder(
            self.token_projection(sequence) + self.positions, src_key_padding_mask=~valid,
        )
        last_observed = encoded[torch.arange(len(sequence)), valid.sum(1) - 1]
        return self.head(torch.cat([last_observed, self.context_projection(context)], dim=1))


class FrozenPrefixPredictor:
    def __init__(self, root: Path):
        protocol = json.loads((root / "protocol.json").read_text(encoding="utf-8"))
        config = json.loads((root / "attention_protocol.json").read_text(encoding="utf-8"))
        self.context_features = [*protocol["portable_features"], "elapsed_min"]
        self.quantiles = np.asarray(protocol["quantile_levels"])
        self.masses = np.diff(np.r_[0, (self.quantiles[:-1] + self.quantiles[1:]) / 2, 1])
        self.seed = protocol["seed"]

        manifest = json.loads((root / "data/manifest.json").read_text(encoding="utf-8"))
        hashes = {item["path"]: item["sha256"] for bundle in manifest["bundles"]
                  if bundle["group"] == "evidence" for item in bundle["files"]}
        normalizer = "outputs/attention/models/normalization.joblib"
        calibrators = "outputs/attention/models/source_calibrators.joblib"
        weights = f"outputs/attention/models/{STEM}.pt"
        for relative in (normalizer, calibrators, weights):
            with (root / relative).open("rb") as stream:
                if hashlib.file_digest(stream, "sha256").hexdigest() != hashes[relative]:
                    raise ValueError(f"Model artifact does not match the pinned release: {relative}")
        self.normalization = joblib.load(root / normalizer)
        self.calibrators = joblib.load(root / calibrators)
        self.model = PrefixArrivalTransformer(config, len(self.context_features), len(self.quantiles))
        self.model.load_state_dict(torch.load(root / weights, map_location="cpu", weights_only=True))
        self.model.eval()

    def predict(self, identity: ForecastIdentity, elapsed_seconds, observed_xy_metres,
                destination_xy_metres, context) -> IssuedForecast:
        """Reissue one checkpoint using its identity and observed-only inputs."""
        if identity.model_version != MODEL_VERSION:
            raise ValueError(f"Expected model version {MODEL_VERSION}")
        checkpoint = identity.checkpoint_min
        sequence, valid = prefix_tokens(
            elapsed_seconds, observed_xy_metres, destination_xy_metres, checkpoint,
        )
        if len(context) != 1:
            raise ValueError("Expected one portable context row for the forecast checkpoint")
        time_atoms = self.predict_atoms(checkpoint, sequence[None], valid[None], context)[0]
        distribution = ArrivalDistribution(tuple(map(float, time_atoms)), tuple(map(float, self.masses)))
        low, median, high = time_atoms[np.searchsorted(self.quantiles, [0.1, 0.5, 0.9])]
        expansion, event_calibrator = self.calibrators[("Prefix transformer", self.seed, checkpoint)]
        raw_probability = distribution.cdf(identity.remaining_deadline_min)
        probability = float(event_calibrator.predict([raw_probability])[0])
        return IssuedForecast(
            trip_id=identity.trip_id, city=identity.city, checkpoint_min=checkpoint,
            issued_at_utc=identity.issued_at_utc, model_version=identity.model_version,
            version=identity.version, calibration_version=identity.calibration_version,
            distribution=distribution, median_min=float(median),
            interval_low_min=float(max(0, low - expansion)),
            interval_high_min=float(min(60 - checkpoint, high + expansion)),
            calibrated_probability=probability,
        )

    def predict_atoms(self, checkpoint, sequences, valid, context, *, batch_size=256, exploratory=False):
        """Infer raw time atoms in positional order for one checkpoint.

        ``exploratory=True`` allows the other whole minutes of the nine-row grid for lab re-runs only.
        """
        check_minute(checkpoint, exploratory)
        count = len(context)
        if (batch_size <= 0 or not count or sequences.shape != (count, 9, 6)
                or valid.shape != (count, 9) or valid.dtype != np.bool_
                or not (valid.sum(axis=1) == checkpoint + 1).all()
                or not context["elapsed_min"].eq(checkpoint).all()):
            raise ValueError("Expected aligned vectors, masks and context for one checkpoint")
        time_atoms = np.empty((count, len(self.quantiles)), dtype=np.float32)
        with torch.inference_mode():
            for start in range(0, count, batch_size):
                batch = slice(start, start + batch_size)
                mask = valid[batch]
                tokens = self.normalization["tokens"].transform(sequences[batch].reshape(-1, 6))
                tokens = np.clip(tokens.astype(np.float32).reshape(-1, 9, 6), -10, 10)
                tokens[~mask] = 0
                rows = context.iloc[batch].loc[:, self.context_features]
                scaled = np.clip(self.normalization["context"].transform(rows), -10, 10).astype(np.float32)
                raw = self.model(torch.from_numpy(tokens), torch.from_numpy(mask), torch.from_numpy(scaled))
                time_atoms[batch] = np.sort(np.clip(raw.numpy() * 57, 0, 60 - checkpoint), axis=1)
        return time_atoms
