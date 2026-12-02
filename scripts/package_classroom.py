"""Archive the verified course artifacts, reproducible source and derived query data."""
import argparse
import csv
import hashlib
import io
import json
from pathlib import Path, PurePosixPath
import subprocess
from zipfile import ZIP_DEFLATED, ZipFile


ROOT = Path(__file__).resolve().parents[1]
SOURCE_DIRS = {"app", "data", "design", "docs", "experiments", "notebooks", "reports",
               "scripts", "src", "tests"}
SOURCE_ROOT = {"README.md", "CONTRIBUTING.md", "requirements.txt", "pyproject.toml", "run.sh", "run.ps1", "AGENTS.md", "CLAUDE.md",
               "CITATION.cff", ".gitignore", ".gitattributes"}


def source_files():
    paths = subprocess.check_output(
        ["git", "-C", str(ROOT), "ls-files", "--cached", "--others", "--exclude-standard", "-z"],
    ).decode("utf-8").split("\0")
    for name in sorted(set(paths) - {""}):
        path = PurePosixPath(name)
        if (path.parts[0] in SOURCE_DIRS or path.name in SOURCE_ROOT or path.name.endswith("_protocol.json")
                or path.name == "protocol.json") and path.suffix.lower() != ".pdf":
            file = ROOT / path
            if file.is_file():
                yield name, file


def derived_data(artifact):
    """Extract the outcome-free issued state dataset already used by the demo."""
    start, stop = '<script type="application/json" id="forecast-data">', "</script>"
    data = json.loads(artifact.read_text(encoding="utf-8").split(start, 1)[1].split(stop, 1)[0])
    stream = io.StringIO(newline="")
    writer = csv.writer(stream, lineterminator="\n")
    atoms = data["quantiles"]
    writer.writerow(["city", "journey_within_city", "checkpoint_min", "calibrated_start13_probability",
                     *(f"q{q:g}_min" for q in atoms)])
    for city, cohort in data["cohorts"].items():
        for point, block in cohort["steps"].items():
            for i, (probability, times) in enumerate(zip(block["p"], block["a"], strict=True), 1):
                writer.writerow([city, i, point, probability, *times])
    distribution = {"model": data["model"], "quantile_levels": atoms, "atom_masses": data["masses"],
                    "calibrated_event": "arrival by recorded start plus 13 minutes", "roles": "paired test journeys",
                    "identity": "stable within-city ordinal from the matching browser snapshot"}
    return stream.getvalue(), json.dumps(distribution, indent=2) + "\n"


def verify_demo(demo):
    receipt = demo.with_suffix(".json")
    audit = json.loads(receipt.read_text(encoding="utf-8"))
    if not audit["cpu_inference_verified"] or hashlib.sha256(demo.read_bytes()).hexdigest() != audit["sha256"]:
        raise ValueError(f"Build the CPU-verified demo before packaging: {demo}")
    return receipt, audit


def create_archive(output, report, slides, reading_copy, research_demo=None):
    demo = ROOT / "outputs/query-lab.html"
    fallback = ROOT / "outputs/query-lab-classroom.html"
    figures = sorted((ROOT / "outputs/approved-figures").glob("*.png"))
    if len(figures) != 11:
        raise ValueError("Extract the 11 approved notebook figures first")
    receipt, _ = verify_demo(demo)
    snapshot, distribution = derived_data(demo)
    output.parent.mkdir(parents=True, exist_ok=True)
    paths = {"report.pdf": report, "slides.pdf": slides, "demo/query-lab.html": demo, "demo/fallback.html": fallback,
             "demo/verification.json": receipt, "notebooks/four-city-walkthrough.html": reading_copy}
    research_note = ""
    if research_demo is not None:
        research_receipt, audit = verify_demo(research_demo)
        if not audit.get("research_calibration_version"):
            raise ValueError("The research demo requires a research calibration version")
        paths.update({"demo/query-lab-research.html": research_demo,
                      "demo/research-verification.json": research_receipt})
        research_note = ("\nThe optional demo/query-lab-research.html enables the Xi'an\n"
                         "research deadline curve. Use the fixed-event demo for the main walkthrough.\n")
    with ZipFile(output, "w", compression=ZIP_DEFLATED, compresslevel=6) as archive:
        archive.writestr("START_HERE.txt", """Taxi Arrival Query Lab

Open report.pdf, slides.pdf, and demo/query-lab.html. The demo and fallback
run offline. Start at Xi'an minute 3, then advance to 5 and 8 before Reveal.

datasets/issued_snapshot.csv contains the outcome-free paired checkpoint
forecasts. See distribution.json for probability masses and the event.
The original trajectory archives retain their source terms. For full
reproduction, find pinned files, source URLs, and SHA-256 values under source/data
and restore the authorized evidence following source/docs/SETUP.md.

The source folder contains the program, notebook inputs, evaluation summaries,
report sources and the approved notebook figures.
""" + research_note)
        archive.writestr("datasets/issued_snapshot.csv", snapshot)
        archive.writestr("datasets/distribution.json", distribution)
        for name, source in paths.items():
            archive.write(source, name)
        for name, source in source_files():
            archive.write(source, "source/" + name)
        for figure in figures:
            archive.write(figure, "source/outputs/approved-figures/" + figure.name)
    with ZipFile(output) as archive:
        if archive.testzip() is not None or len(archive.namelist()) != len(set(archive.namelist())):
            raise ValueError("Classroom ZIP failed its integrity check")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--slides", type=Path, required=True)
    parser.add_argument("--notebook-html", type=Path, required=True)
    parser.add_argument("--research-demo", type=Path, help="Include the CPU-verified opt-in research demo")
    parser.add_argument("--output", type=Path, default=ROOT / "dist/taxi_arrival_query_lab.zip")
    args = parser.parse_args()
    print(create_archive(args.output, args.report, args.slides, args.notebook_html, args.research_demo))


if __name__ == "__main__":
    main()
