"""
Execute each .tst from the configured suite via the shared EmbITE engine.

Same DSL files as ``python -m src.embite`` — pytest only asserts on results.

Run on hardware:
  EMBITE_RUN_HARDWARE=1 EMBITE_DUT_PASSWORD=*** \\
    EMBITE_SUITE=os pytest tests/integration -m hardware -v
"""

from __future__ import annotations

import pytest

from src.embite_engine import format_tst_failures


@pytest.mark.hardware
def test_dsl_tst_file(embite_runtime, tst_relative_path: str):
    result = embite_runtime.run_tst_file(tst_relative_path)

    if result.file_status == "SKIP":
        pytest.skip(result.message or "no actions or halted run")

    assert result.file_status == "PASS", format_tst_failures(result)