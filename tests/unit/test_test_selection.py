"""Unit tests for suite resolution (no DUT)."""

from pathlib import Path

from utility.config_manager import ConfigManager
from utility.test_selection import resolve_test_files


def test_resolve_default_tests_pi5():
    root = Path(__file__).resolve().parents[2]
    config_path = root / "projects/raspberry_pi5/config/project.yaml"
    config = ConfigManager(config_path).load()
    paths, label = resolve_test_files(config, None)
    assert paths == ["tests_linux/USB.tst"]
    assert "default" in label


def test_resolve_validation_suite():
    root = Path(__file__).resolve().parents[2]
    config_path = root / "projects/raspberry_pi5/config/project.yaml"
    config = ConfigManager(config_path).load()
    paths, label = resolve_test_files(config, "validation")
    assert "tests_linux/system.tst" in paths
    assert "tests_linux/NET_read_only.tst" in paths
    assert "suite" in label