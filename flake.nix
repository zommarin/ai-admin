{
  description = "ai-admin: bookkeeping helpers (invoice processing, etc.)";

  inputs = {
    nixpkgs.url = "github:NixOS/nixpkgs/nixpkgs-unstable";
    flake-utils.url = "github:numtide/flake-utils";
  };

  outputs = { self, nixpkgs, flake-utils }:
    flake-utils.lib.eachDefaultSystem (system:
      let
        pkgs = import nixpkgs { inherit system; };
      in
      {
        devShells.default = pkgs.mkShell {
          packages = [
            # PDF text extraction for invoice processing (pdftotext, pdfinfo, ...).
            pkgs.poppler-utils

            # OCR for image-only PDFs (scanned receipts, etc.).
            pkgs.ocrmypdf
            (pkgs.tesseract.override {
              enableLanguages = [ "eng" "swe" ];
            })

            # Modern Python tooling.
            pkgs.uv
            pkgs.python313

            # Command runner for repo tasks; see ./justfile.
            pkgs.just
          ];

          shellHook = ''
            export PROJECT_ROOT="$PWD"
            export UV_CACHE_DIR="$PROJECT_ROOT/.uv-cache"
          '';
        };
      });
}
