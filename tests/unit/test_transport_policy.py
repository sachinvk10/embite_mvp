"""Transport pre-check for U-Boot vs SSH."""

import pytest

from src.embite_engine import TransportPolicyError, validate_transport_policy


def test_uboot_paths_require_serial():
    config = {
        "dut": {
            "connection": {"type": "ssh"},
            "boot_connection": {"type": "serial", "port": ""},
        }
    }
    with pytest.raises(TransportPolicyError):
        validate_transport_policy(config, ["tests_uboot/smoke.tst"])


def test_linux_paths_allow_ssh_only():
    config = {
        "dut": {
            "connection": {"type": "ssh"},
            "boot_connection": {"type": "serial", "port": ""},
        }
    }
    validate_transport_policy(config, ["tests_linux/system.tst"])