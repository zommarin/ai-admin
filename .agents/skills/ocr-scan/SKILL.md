---
name: ocr-scan
description: OCR image-only PDFs using tesseract via the nix devShell. Extracts text from scanned receipts, invoices, and other image-embedded PDFs. Optionally saves OCR output as sidecar `.ocr.txt` files. Use when pdftotext returns empty/whitespace on a PDF, or when the user says "OCR this", "scan this receipt", "extract text from image PDF".
---

# ocr-scan

Extracts text from image-only PDFs (scanned receipts, photographed invoices, etc.) using tesseract OCR. These are PDFs where `pdftotext` returns empty or near-empty output because the content is embedded as raster images with no text layer.

## Tooling

Provided by the repo's nix flake (`flake.nix` -> devShell):

| Tool            | Nix package                                         | Purpose                                    |
| --------------- | --------------------------------------------------- | ------------------------------------------ |
| `pdftotext`     | `pkgs.poppler-utils`                                | Detect image-only PDFs (empty output)      |
| `pdftoppm`      | `pkgs.poppler-utils`                                | Convert PDF pages to PNG for tesseract     |
| `tesseract`     | `pkgs.tesseract` (override: eng + swe)              | OCR engine                                 |
| `ocrmypdf`      | `pkgs.ocrmypdf`                                     | Higher-level OCR pipeline (currently broken on nix/macOS, see below) |

Languages bundled: **English (`eng`), Swedish (`swe`)**. Add more in `flake.nix` `enableLanguages` as needed.

## Critical: nix leptonica fopen bug (macOS)

**tesseract cannot open files by path** in the current nix build. Leptonica's `fopenReadStream` fails on every file path.

### Workaround: pipe via stdin

Feed the image through stdin instead of passing a filename:

```bash
# Convert PDF page to PNG, then pipe to tesseract
pdftoppm -png -r 300 -singlefile input.pdf /tmp/ocr_page
tesseract stdin stdout -l swe+eng < /tmp/ocr_page.png
```

Key points:
- First argument must be literally `stdin` (tells tesseract to read from stdin)
- Second argument `stdout` prints to stdout; use a path to write to file
- `< /tmp/ocr_page.png` pipes the image bytes
- `-l swe+eng` for Swedish + English (order matters for primary language)
- `TESSDATA_PREFIX` is set by the nix wrapper script; no manual export needed

### ocrmypdf status

`ocrmypdf` shells out to tesseract internally and hits the same leptonica bug. Do not use `ocrmypdf` — use the `pdftoppm` + `tesseract stdin` pipeline above.

## Workflow: OCR a single PDF

```bash
# 1. Check if PDF is image-only
txt=$(pdftotext -layout "receipt.pdf" - | tr -d ' \n\t' | wc -c)
if [ "$txt" -lt 10 ]; then
  echo "Image-only PDF, needs OCR"
fi

# 2. Convert to PNG (300 DPI, single page)
pdftoppm -png -r 300 -singlefile "receipt.pdf" /tmp/ocr_page

# 3. OCR via stdin
tesseract stdin stdout -l swe+eng < /tmp/ocr_page.png

# 4. Optionally save as sidecar file
tesseract stdin stdout -l swe+eng < /tmp/ocr_page.png > "receipt.ocr.txt"
```

For multi-page PDFs, omit `-singlefile` and loop over `pdftoppm` output:

```bash
pdftoppm -png -r 300 "multipage.pdf" /tmp/ocr_page
for pg in /tmp/ocr_page-*.png; do
  tesseract stdin stdout -l swe+eng < "$pg"
done > "multipage.ocr.txt"
```

## Sidecar `.ocr.txt` convention

When OCR-ing receipts for the invoice rename workflow, save the tesseract output as `<canonical-name>.ocr.txt` next to the PDF. This makes the text grep-able for future searches without re-running OCR.

## OCR quality notes

- **300 DPI** (`-r 300`) is the sweet spot. Lower gives poor recognition; higher wastes time.
- **Mixed languages**: `-l swe+eng` handles most cases. Order the primary language first.
- **Thermal receipt photos** (card terminals): lower quality. Look for `TOTAL`, `SUMMA`, `ATT BETALA` lines.

## Updating this skill

Update when:
- The nix leptonica bug is fixed upstream — remove the stdin workaround and switch to direct file paths / `ocrmypdf`.
- New languages are needed — add to `flake.nix` `enableLanguages` and document here.
