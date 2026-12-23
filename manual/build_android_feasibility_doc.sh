#!/usr/bin/env bash
# Build EmbITE_Android_RK_TFT_Feasibility.docx / .doc from markdown.
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"
PY="${ROOT}/.venv/bin/python"
if [[ ! -x "$PY" ]]; then
  echo "Create .venv and: pip install pypandoc-binary" >&2
  exit 1
fi
"$PY" - <<'PY'
import pypandoc
from pathlib import Path
import shutil

src = Path("manual/EmbITE_Android_RK_TFT_Feasibility.md")
base = Path("manual/EmbITE_Android_RK_TFT_Feasibility")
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
print("Wrote", base.with_suffix(".docx"), "and", base.with_suffix(".doc"))
PY