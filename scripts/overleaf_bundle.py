"""Bundle the final report and slides into one ZIP that compiles as-is on Overleaf (pdfLaTeX).

    python scripts/overleaf_bundle.py                    # writes outputs/overleaf-final.zip

Sources live in ``reports/final/report/`` (main.tex, results.tex, references.tex) and
``reports/final/slides/slides.tex``. The notebook figures they include are taken from
``outputs/approved-figures/`` when ``python -m taxi_arrival.notebook_figures`` has built it, else from the
committed byte-identical copies in ``reports/final/figures/approved/``. This script copies the sources,
``reports/final/figures`` and exactly the approved figures the sources include into a flat project, and points
``\\graphicspath`` at the bundled copy. Upload the ZIP with Overleaf's "New project > Upload project",
then compile ``main.tex`` and ``slides.tex`` (set each as the main document in turn).
"""
import argparse
import hashlib
from pathlib import Path
import re
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
FINAL = ROOT / "reports/final"
SOURCES = [FINAL / "report/main.tex", FINAL / "report/results.tex", FINAL / "report/references.tex",
           FINAL / "slides/slides.tex"]
APPROVED = [ROOT / "outputs/approved-figures", FINAL / "figures/approved"]
OLD_PATH = r"\graphicspath{{../../../outputs/approved-figures/}{../figures/approved/}{../}}"
NEW_PATH = r"\graphicspath{{approved-figures/}}"
INCLUDE = re.compile(r"\\includegraphics(?:\[[^\]]*\])?\{([^}]+)\}")


def needed_figures(sources):
    """Approved figures the sources include (anything not under figures/ resolves via graphicspath)."""
    names = set()
    for text in sources.values():
        for name in INCLUDE.findall(text):
            if not name.startswith("figures/"):
                names.add(name)
    return sorted(names)


def build(output):
    sources = {path.name: path.read_text(encoding="utf-8") for path in sorted(SOURCES, key=lambda p: p.name)}
    for name in ("main.tex", "slides.tex"):
        if sources[name].count(OLD_PATH) != 1:
            raise ValueError(f"{name}: expected one {OLD_PATH}")
        sources[name] = sources[name].replace(OLD_PATH, NEW_PATH)
    figures = needed_figures(sources)
    found = {name: next((folder / name for folder in APPROVED if (folder / name).is_file()), None) for name in figures}
    missing = [name for name, path in found.items() if path is None]
    if missing:
        raise FileNotFoundError("Run python -m taxi_arrival.notebook_figures first; missing " + ", ".join(missing))
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, text in sources.items():
            archive.writestr(name, text)
        for path in sorted((FINAL / "figures").glob("*")):
            if path.is_file():
                archive.write(path, "figures/" + path.name)
        for name in figures:
            archive.write(found[name], "approved-figures/" + name)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(f"{output}  {len(sources)} sources, {len(figures)} approved figures  sha256 {digest}")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/overleaf-final.zip")
    build(parser.parse_args().output)


if __name__ == "__main__":
    main()
