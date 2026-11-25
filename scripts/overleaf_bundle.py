"""Bundle the final report and slides into one ZIP that compiles as-is on Overleaf (pdfLaTeX).

    python scripts/overleaf_bundle.py                    # writes outputs/overleaf-final.zip

The TeX sources read the notebook figures from ``outputs/approved-figures/``, which is built locally
from the private evidence and is not in git. This script copies the sources, ``reports/final/figures``
and exactly the approved figures the sources include into a flat project, and points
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
APPROVED = ROOT / "outputs/approved-figures"
OLD_PATH = r"\graphicspath{{../../outputs/approved-figures/}}"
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
    sources = {path.name: path.read_text(encoding="utf-8") for path in sorted(FINAL.glob("*.tex"))}
    for name in ("main.tex", "slides.tex"):
        if sources[name].count(OLD_PATH) != 1:
            raise ValueError(f"{name}: expected one {OLD_PATH}")
        sources[name] = sources[name].replace(OLD_PATH, NEW_PATH)
    figures = needed_figures(sources)
    missing = [name for name in figures if not (APPROVED / name).is_file()]
    if missing:
        raise FileNotFoundError("Run the approved notebook first; missing " + ", ".join(missing))
    output.parent.mkdir(parents=True, exist_ok=True)
    with ZipFile(output, "w", ZIP_DEFLATED) as archive:
        for name, text in sources.items():
            archive.writestr(name, text)
        for path in sorted((FINAL / "figures").glob("*")):
            archive.write(path, "figures/" + path.name)
        for name in figures:
            archive.write(APPROVED / name, "approved-figures/" + name)
    digest = hashlib.sha256(output.read_bytes()).hexdigest()
    print(f"{output}  {len(sources)} sources, {len(figures)} approved figures  sha256 {digest}")
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=ROOT / "outputs/overleaf-final.zip")
    build(parser.parse_args().output)


if __name__ == "__main__":
    main()
