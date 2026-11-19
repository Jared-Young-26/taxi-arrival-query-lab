"""Extract the eleven recorded figure groups from the approved notebook."""
import base64
import json
from pathlib import Path

FIGURES = (
    (5, "01_project_flow", "From recorded GPS to answer sets"),
    (8, "02_data_and_partitions", "City cohorts and episode lengths"),
    (9, "03_observed_city_maps", "Recorded geography"),
    (11, "04_input_context", "Weather and observed travel context"),
    (19, "05_map_to_probability", "GPS, finite distributions and arrival probability"),
    (21, "06_accuracy_and_coverage", "Point accuracy and interval coverage"),
    (22, "07_tail_and_reliability", "Long-trip reliability"),
    (23, "08_city_rotation", "City rotation and transfer"),
    (27, "09_local_experience", "Limited local experience"),
    (28, "10_journey_progression", "Within-journey forecast updates"),
    (32, "11_queries_cost_and_freshness", "Query cost and freshness"),
)


def notebook_figures(root):
    notebook = json.loads((root / "notebooks/00_final_project.ipynb").read_text(encoding="utf-8"))
    for number, stem, title in FIGURES:
        images = [out["data"]["image/png"] for out in notebook["cells"][number]["outputs"]
                  if "image/png" in out.get("data", {})]
        if len(images) != 1:
            raise ValueError(f"Expected one approved PNG in cell {number}")
        yield stem, title, "".join(images[0])


if __name__ == "__main__":
    root = Path.cwd()
    output = root / "outputs/approved-figures"
    output.mkdir(parents=True, exist_ok=True)
    for stem, _, encoded in notebook_figures(root):
        (output / (stem + ".png")).write_bytes(base64.b64decode(encoded, validate=True))
