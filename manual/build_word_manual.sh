#!/usr/bin/env bash
# Regenerate EmbITE_Complete_Manual.doc / .docx from markdown sources.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="${ROOT}/.venv/bin/python"
if [[ ! -x "$PY" ]]; then
  echo "Create .venv and install: pip install pypandoc-binary markdown" >&2
  exit 1
fi
"$PY" "${ROOT}/manual/_merge_manuals.py"
"$PY" - <<'PY'
import pypandoc
from pathlib import Path
import shutil

src = Path("manual/EmbITE_Complete_Manual.md")
base = Path("manual/EmbITE_Complete_Manual")
pypandoc.convert_file(
    str(src),
    "docx",
    outputfile=str(base.with_suffix(".docx")),
    extra_args=["--toc", "--toc-depth=3", "--standalone"],
)
pypandoc.convert_file(
    str(src),
    "rtf",
    outputfile=str(base.with_suffix(".rtf")),
    extra_args=["--toc", "--toc-depth=3", "--standalone"],
)
shutil.copy2(base.with_suffix(".rtf"), base.with_suffix(".doc"))
print("Wrote", base.with_suffix(".docx"), base.with_suffix(".doc"))
PY