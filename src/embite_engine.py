"""
EmbITE shared execution engine — used by CLI (src/embite.py) and pytest.
"""

from __future__ import annotations

import getpass
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from board_actions.board_actions import BoardActions
from lib.hdmi import HDMI
from lib.network import NetworkValidation
from lib.pm import PowerManagement
from lib.serial import SerialValidation
from lib.storage import Storage
from lib.usb import USB
from utility.action_registry import ActionRegistry
from utility.config_manager import ConfigManager
from utility.executor import TestExecutor
from utility.logger import RunLogger
from utility.parser import TestParser
from utility.runtime_context import RuntimeContext
from utility.test_selection import resolve_test_files


class TransportPolicyError(ValueError):
    """Raised when suite transport does not match connection (e.g. U-Boot without serial)."""


@dataclass
class ProjectContext:
    project_path: Path
    config: dict[str, Any]
    config_path: Path
    project_name: str
    dut_config: dict[str, Any]
    tests_config: list[str]
    tests_selection_label: str
    reporting_config: dict[str, Any]
    storage_config: dict[str, Any]
    hdmi_config: dict[str, Any]
    pm_config: dict[str, Any]
    network_config: dict[str, Any]
    serial_config: dict[str, Any]


@dataclass
class RunResult:
    overall_status: str
    run_report: dict[str, Any]
    logger: RunLogger
    project_context: ProjectContext
    config: dict[str, Any]


@dataclass
class TstFileResult:
    relative_path: str
    results: list[dict[str, Any]]
    file_status: str  # PASS | FAIL | BLOCKED | SKIP
    message: str = ""


@dataclass
class EmbiteRuntime:
    """Connected DUT session with DSL executor (one per EmbITE run / pytest session)."""

    context: ProjectContext
    logger: RunLogger
    board: BoardActions
    parser: TestParser
    executor: TestExecutor
    run_report: dict[str, Any] = field(default_factory=dict)
    overall_status: str = "PASS"
    halt_execution: bool = False
    connection_established: bool = False

    def disconnect(self) -> None:
        if self.board and self.connection_established:
            try:
                self.board.disconnect()
                self.logger.info("DUT disconnected")
            except Exception as exc:
                self.logger.warning(f"DUT disconnect warning: {exc}")
            self.connection_established = False

    def run_tst_file(self, test_entry: str) -> TstFileResult:
        """Parse and execute one .tst path relative to project_path."""

        if self.halt_execution:
            return TstFileResult(
                relative_path=test_entry,
                results=[],
                file_status="SKIP",
                message="Skipped — prior BLOCKED halted run",
            )

        test_file = self.context.project_path / test_entry
        self.logger.info(f"Test file: {test_file}")

        actions = self.parser.parse(test_file)
        if not actions:
            self.logger.warning(f"No actions found in {test_file}")
            return TstFileResult(
                relative_path=test_entry,
                results=[],
                file_status="SKIP",
                message="No DSL actions in file",
            )

        for action in actions:
            self.logger.info(f"DSL: {action['raw']}")

        results = self.executor.execute(actions)
        self.run_report.setdefault("test_runs", []).append(
            {
                "file": str(test_file),
                "results": results,
            }
        )

        file_status = "PASS"
        for result in results:
            action_display = result.get("raw", result.get("action", ""))
            status = result.get("status", "FAIL")

            if status == "PASS":
                self.logger.pass_result(
                    f"{action_display} -> {result.get('result', '')}"
                )
            elif status == "BLOCKED":
                if self.overall_status == "PASS":
                    self.overall_status = "BLOCKED"
                file_status = "BLOCKED"
                self.logger.blocked(
                    f"{action_display} -> {result.get('error', '')}"
                )
                self.logger.blocked(
                    "Execution halted. Remaining DSL actions will not run "
                    "until the safety condition is resolved."
                )
                self.halt_execution = True
                break
            else:
                self.overall_status = "FAIL"
                file_status = "FAIL"
                self.logger.fail_result(
                    f"{action_display} -> {result.get('error', '')}"
                )

        return TstFileResult(
            relative_path=test_entry,
            results=results,
            file_status=file_status,
        )

    def run_all_configured_tests(self) -> str:
        for test_entry in self.context.tests_config:
            if self.halt_execution:
                break
            self.run_tst_file(test_entry)
        self.run_report["overall_status"] = self.overall_status
        self.logger.info(f"Overall status: {self.overall_status}")
        return self.overall_status


def _apply_dut_env_overrides(dut_config: dict[str, Any]) -> dict[str, Any]:
    dut_config = dict(dut_config or {})
    host_override = os.environ.get("EMBITE_DUT_HOST", "").strip()
    user_override = os.environ.get("EMBITE_DUT_USERNAME", "").strip()
    if not host_override and not user_override:
        return dut_config
    connection_override = dict(dut_config.get("connection", {}) or {})
    if host_override:
        connection_override["host"] = host_override
    if user_override:
        connection_override["username"] = user_override
    dut_config["connection"] = connection_override
    return dut_config


def _apply_hdmi_env_overrides(hdmi_config: dict[str, Any]) -> dict[str, Any]:
    hdmi_config = dict(hdmi_config or {})
    ports_override = os.environ.get("EMBITE_HDMI_EXPECTED_PORTS", "").strip().lower()
    if ports_override in {"skip", "any", "none", "off"}:
        hdmi_config.pop("expected_ports", None)
        hdmi_config["strict_port_count"] = False
    elif ports_override.isdigit():
        hdmi_config["expected_ports"] = int(ports_override)

    strict_override = os.environ.get("EMBITE_HDMI_STRICT_PORTS", "").strip().lower()
    if strict_override in {"0", "false", "no", "off"}:
        hdmi_config["strict_port_count"] = False
    elif strict_override in {"1", "true", "yes", "on"}:
        hdmi_config["strict_port_count"] = True
    return hdmi_config


def _apply_serial_env_overrides(serial_config: dict[str, Any]) -> dict[str, Any]:
    serial_config = dict(serial_config or {})
    host_serial = os.environ.get("EMBITE_HOST_SERIAL_PORT", "").strip()
    if host_serial:
        serial_config["host_port"] = host_serial
    return serial_config


def validate_transport_policy(
    config: dict[str, Any],
    test_paths: list[str],
) -> None:
    """U-Boot tests under tests_uboot/ require serial boot_connection."""

    dut = config.get("dut", {}) or {}
    boot = dut.get("boot_connection", {}) or {}
    has_uboot = any(
        "tests_uboot" in p.replace("\\", "/") for p in test_paths
    )
    if not has_uboot:
        return

    port = (boot.get("port") or "").strip() or os.environ.get(
        "EMBITE_HOST_SERIAL_PORT",
        "",
    ).strip()
    if boot.get("type") != "serial" or not port:
        raise TransportPolicyError(
            "U-Boot tests require serial console.\n"
            "  Configure dut.boot_connection.type: serial and port (or "
            "EMBITE_HOST_SERIAL_PORT), then re-run.\n"
            "  SSH-only connection cannot run tests under tests_uboot/."
        )


def load_project_context(
    project_path: Path,
    suite: str | None = None,
) -> ProjectContext:
    project_path = project_path.resolve()
    config_path = project_path / "config" / "project.yaml"
    config = ConfigManager(config_path).load()

    project_config = config.get("project", {}) or {}
    dut_config = _apply_dut_env_overrides(config.get("dut", {}) or {})
    tests_config, tests_selection_label = resolve_test_files(config, suite)
    validate_transport_policy(config, tests_config)

    project_name = project_config.get("name", project_path.name)

    return ProjectContext(
        project_path=project_path,
        config=config,
        config_path=config_path,
        project_name=project_name,
        dut_config=dut_config,
        tests_config=tests_config,
        tests_selection_label=tests_selection_label,
        reporting_config=config.get("reporting", {}) or {},
        storage_config=config.get("storage", {}) or {},
        hdmi_config=_apply_hdmi_env_overrides(config.get("hdmi", {}) or {}),
        pm_config=config.get("pm", {}) or {},
        network_config=config.get("network", {}) or {},
        serial_config=_apply_serial_env_overrides(config.get("serial", {}) or {}),
    )


def register_dsl_actions(
    action_registry: ActionRegistry,
    board: BoardActions,
    runtime_context: RuntimeContext,
    *,
    storage_config: dict[str, Any],
    hdmi_config: dict[str, Any],
    pm_config: dict[str, Any],
    network_config: dict[str, Any],
    serial_config: dict[str, Any],
) -> None:
    usb = USB(board_actions=board, runtime_context=runtime_context)
    storage = Storage(
        board_actions=board,
        runtime_context=runtime_context,
        storage_config=storage_config,
    )
    hdmi = HDMI(
        board_actions=board,
        runtime_context=runtime_context,
        hdmi_config=hdmi_config,
    )
    pm = PowerManagement(
        board_actions=board,
        runtime_context=runtime_context,
        pm_config=pm_config,
    )
    net = NetworkValidation(
        board_actions=board,
        runtime_context=runtime_context,
        network_config=network_config,
    )
    serial = SerialValidation(
        board_actions=board,
        runtime_context=runtime_context,
        serial_config=serial_config,
    )

    action_registry.register("USB_LIST", usb.list_devices)
    action_registry.register("USB_PERIPHERALS", usb.peripherals)
    action_registry.register("USB_DETECT", usb.detect_ports)
    action_registry.register("USB_SELECT", usb.select_ports)

    action_registry.register("STORAGE_INSPECT", storage.inspect)
    action_registry.register("STORAGE_CHECK_MOUNT", storage.check_mount)
    action_registry.register("STORAGE_UNMOUNT", storage.unmount)
    action_registry.register("STORAGE_MOUNT", storage.mount)
    action_registry.register("PARTITION_LIST", storage.list_partitions)
    action_registry.register("PARTITION_CREATE", storage.create_partition)
    action_registry.register("FILESYSTEM_DETECT", storage.detect_filesystem)
    action_registry.register("FILESYSTEM_CREATE", storage.create_filesystem)

    for name, fn in (
        ("HDMI_LIST", hdmi.list_ports),
        ("HDMI_DETECT", hdmi.detect_ports),
        ("HDMI_SELECT", hdmi.select_ports),
        ("HDMI_STATUS", hdmi.status),
        ("HDMI_EDID", hdmi.edid),
        ("HDMI_MODES", hdmi.modes),
        ("HDMI_CURRENT_MODE", hdmi.current_mode),
        ("HDMI_SET_MODE", hdmi.set_mode),
        ("HDMI_AUDIO", hdmi.audio),
        ("HDMI_SIGNAL", hdmi.signal),
        ("HDMI_EDID_DUMP", hdmi.edid_dump),
        ("HDMI_TIMING", hdmi.timing),
        ("HDMI_BANDWIDTH", hdmi.bandwidth),
        ("HDMI_LINK_INFO", hdmi.link_info),
        ("HDMI_AUDIO_DETAIL", hdmi.audio_detail),
    ):
        action_registry.register(name, fn)

    for name, fn in (
        ("PM_LIST", pm.list_capabilities),
        ("PM_DETECT", pm.detect),
        ("PM_CPU_INFO", pm.cpu_info),
        ("PM_CPU_IDLE", pm.cpu_idle),
        ("PM_THERMAL", pm.thermal),
        ("PM_THROTTLE", pm.throttle),
        ("PM_POWER_SUPPLY", pm.power_supply),
        ("PM_SUSPEND_INFO", pm.suspend_info),
    ):
        action_registry.register(name, fn)

    for name, fn in (
        ("NET_CAPABILITIES", net.capabilities),
        ("NET_LIST", net.list_interfaces),
        ("NET_DETECT", net.detect),
        ("NET_SELECT", net.select_interfaces),
        ("NET_STATUS", net.status),
        ("NET_ADDRESSES", net.addresses),
        ("NET_ETHTOOL", net.ethtool_info),
        ("NET_STATS", net.statistics),
        ("NET_ROUTES", net.routes),
        ("NET_GATEWAY", net.gateway),
        ("NET_DNS", net.dns),
        ("NET_PING", net.ping_check),
    ):
        action_registry.register(name, fn)

    for name, fn in (
        ("SERIAL_CAPABILITIES", serial.capabilities),
        ("SERIAL_LIST", serial.list_ports),
        ("SERIAL_DETECT", serial.detect_ports),
        ("SERIAL_SELECT", serial.select_ports),
        ("SERIAL_STATUS", serial.status),
    ):
        action_registry.register(name, fn)


def create_logger(context: ProjectContext) -> RunLogger:
    reporting = context.reporting_config
    report_directory = context.project_path / reporting.get(
        "directory",
        "report/runs",
    )
    return RunLogger(
        project_name=context.project_name,
        report_directory=report_directory,
        enabled=bool(reporting.get("enabled", False)),
        console=bool(reporting.get("console", True)),
    )


def connect_runtime(
    context: ProjectContext,
    logger: RunLogger,
    *,
    interactive_password: bool = True,
) -> EmbiteRuntime:
    """Connect to DUT, build registry, return ready runtime."""

    connection_config = context.dut_config.get("connection", {}) or {}
    password = None
    if connection_config.get("password_prompt", False):
        password = os.environ.get("EMBITE_DUT_PASSWORD")
        if not password and interactive_password:
            password = getpass.getpass("DUT password: ")
        elif not password and not interactive_password:
            raise RuntimeError(
                "EMBITE_DUT_PASSWORD is required for non-interactive runs (pytest/CI)."
            )

    logger.info("EmbITE MVP execution started")
    logger.info(f"Project: {context.project_name}")
    logger.info(f"Project path: {context.project_path}")
    logger.info(f"Configuration: {context.config_path}")
    logger.info(f"Test selection: {context.tests_selection_label}")
    for test_entry in context.tests_config:
        logger.info(f"  - {test_entry}")
    if logger.log_path:
        logger.info(f"Report log: {logger.log_path}")

    allow_overwrite = (
        context.storage_config.get("safety", {}) or {}
    ).get("allow_overwrite", False)
    logger.info(f"Storage allow_overwrite: {allow_overwrite}")

    board = BoardActions(dut_config=context.dut_config, password=password)
    logger.info(
        "DUT: "
        + str(
            context.dut_config.get(
                "name",
                context.dut_config.get("platform", "unknown"),
            )
        )
    )
    logger.info(
        "Connection: "
        + str(connection_config.get("type", "unknown"))
        + " -> "
        + str(connection_config.get("host", "unknown"))
    )

    board.connect()
    logger.pass_result("DUT connection established")
    environment = board.detect_environment()
    logger.info(f"Detected environment: {environment}")

    logger.info("===== DUT board profile =====")
    logger.info(f"project_dut_name={context.dut_config.get('name', 'unknown')}")
    logger.info(f"project_platform={context.dut_config.get('platform', 'unknown')}")
    logger.info(f"connection_host={connection_config.get('host', 'unknown')}")

    run_report: dict[str, Any] = {
        "project_name": context.project_name,
        "tests_selection_label": context.tests_selection_label,
        "connection_host": connection_config.get("host", "unknown"),
        "board_profile_text": "",
        "test_runs": [],
        "overall_status": "PASS",
    }

    try:
        profile_text = board.get_board_profile()
        run_report["board_profile_text"] = profile_text
        for line in profile_text.splitlines():
            logger.info(line)
    except Exception as exc:
        logger.warning(f"Board profile collection warning: {exc}")
    logger.info("===== End board profile =====")

    runtime_context = RuntimeContext()
    action_registry = ActionRegistry(board)
    register_dsl_actions(
        action_registry,
        board,
        runtime_context,
        storage_config=context.storage_config,
        hdmi_config=context.hdmi_config,
        pm_config=context.pm_config,
        network_config=context.network_config,
        serial_config=context.serial_config,
    )

    return EmbiteRuntime(
        context=context,
        logger=logger,
        board=board,
        parser=TestParser(),
        executor=TestExecutor(action_registry),
        run_report=run_report,
        connection_established=True,
    )


def run_embite_project(
    project_path: str | Path,
    suite: str | None = None,
    *,
    interactive_password: bool = True,
) -> RunResult:
    """Full project run — same core path as CLI (without HTML/email side effects)."""

    context = load_project_context(Path(project_path), suite=suite)
    logger = create_logger(context)
    runtime: EmbiteRuntime | None = None
    overall_status = "FAIL"

    try:
        runtime = connect_runtime(
            context,
            logger,
            interactive_password=interactive_password,
        )
        overall_status = runtime.run_all_configured_tests()
    except Exception:
        logger.exception("EmbITE execution failed")
        raise
    finally:
        if runtime:
            runtime.disconnect()
        logger.info(f"Final status: {overall_status}")
        logger.close()

    assert runtime is not None
    return RunResult(
        overall_status=overall_status,
        run_report=runtime.run_report,
        logger=logger,
        project_context=context,
        config=context.config,
    )


def format_tst_failures(result: TstFileResult) -> str:
    if result.file_status == "SKIP":
        return result.message or "skipped"
    bad = [
        r
        for r in result.results
        if r.get("status") in ("FAIL", "BLOCKED")
    ]
    if not bad:
        return result.message or f"file_status={result.file_status}"
    return "\n".join(
        f"{r.get('raw', r.get('action'))}: {r.get('status')} — "
        f"{r.get('error', r.get('result', ''))}"
        for r in bad
    )