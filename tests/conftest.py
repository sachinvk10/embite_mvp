"""Pytest fixtures for EmbITE DSL integration tests."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from src.embite_engine import (
    create_logger,
    connect_runtime,
    load_project_context,
)


def _hardware_enabled() -> bool:
    return os.environ.get("EMBITE_RUN_HARDWARE", "").strip().lower() in {
        "1",
        "true",
        "yes",
        "on",
    }


def pytest_configure(config):
    config.addinivalue_line(
        "markers",
        "hardware: live DUT SSH required",
    )


def pytest_collection_modifyitems(config, items):
    if _hardware_enabled():
        return
    skip = pytest.mark.skip(
        reason="Set EMBITE_RUN_HARDWARE=1 and EMBITE_DUT_PASSWORD for DUT tests",
    )
    for item in items:
        if "hardware" in item.keywords:
            item.add_marker(skip)


@pytest.fixture(scope="session")
def embite_project_path() -> Path:
    raw = os.environ.get(
        "EMBITE_PROJECT",
        "projects/raspberry_pi5",
    )
    return Path(raw).resolve()


@pytest.fixture(scope="session")
def embite_suite() -> str | None:
    suite = os.environ.get("EMBITE_SUITE", "os").strip()
    return suite or None


@pytest.fixture(scope="session")
def embite_project_context(embite_project_path, embite_suite):
    return load_project_context(embite_project_path, embite_suite)


@pytest.fixture(scope="session")
def embite_runtime(embite_project_context):
    logger = create_logger(embite_project_context)
    runtime = connect_runtime(
        embite_project_context,
        logger,
        interactive_password=False,
    )
    yield runtime
    runtime.disconnect()
    logger.close()


def pytest_generate_tests(metafunc):
    if "tst_relative_path" not in metafunc.fixturenames:
        return

    project = Path(
        os.environ.get("EMBITE_PROJECT", "projects/raspberry_pi5"),
    )
    suite = os.environ.get("EMBITE_SUITE", "os").strip() or None
    context = load_project_context(project.resolve(), suite)
    paths = context.tests_config
    metafunc.parametrize("tst_relative_path", paths, ids=paths)