"""Fabrique les PDF de test de `jarvis bench`, identiques sur toutes les machines.

- `document-texte.pdf` : 4 pages de texte pseudo-français (texte extractible) ;
- `document-scanne.pdf` : les mêmes pages transformées en images, comme un scan.

Aucun vrai document n'est utilisé. Nécessite macOS (`cupsfilter`).

Utilisation : uv run python scripts/make_bench_pdfs.py ~/pdf-bench
"""

import subprocess
import sys
import tempfile
from pathlib import Path

import pypdfium2 as pdfium

from jarvis.bench import filler_text

PAGES = 4
TOKENS_PER_PAGE = 450
SCAN_DPI = 200


def main(output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    text_pdf = output_dir / "document-texte.pdf"
    scan_pdf = output_dir / "document-scanne.pdf"

    pages = [
        f"Chapitre {i + 1} : document de test\n\n" + filler_text(TOKENS_PER_PAGE, seed=50 + i)
        for i in range(PAGES)
    ]
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / "texte.txt"
        source.write_text("\n\f".join(pages) + "\n", encoding="utf-8")
        with text_pdf.open("wb") as out:
            subprocess.run(
                ["cupsfilter", str(source)], stdout=out, stderr=subprocess.DEVNULL, check=True
            )

    document = pdfium.PdfDocument(str(text_pdf))
    images = [
        document[i].render(scale=SCAN_DPI / 72).to_pil().convert("RGB")
        for i in range(len(document))
    ]
    images[0].save(scan_pdf, save_all=True, append_images=images[1:], resolution=SCAN_DPI)

    for path in (text_pdf, scan_pdf):
        print(f"{path} : {len(pdfium.PdfDocument(str(path)))} pages")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("Utilisation : uv run python scripts/make_bench_pdfs.py <dossier>")
    main(Path(sys.argv[1]).expanduser())
