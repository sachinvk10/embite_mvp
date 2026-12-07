"""
EmbITE MVP - Main Execution Entry Point

File:
    src/embite.py

Purpose:
    This module is the main orchestration layer for the EmbITE MVP.

    It does not implement hardware-specific validation logic directly.
    Instead, it connects all major EmbITE framework components:

        Project Configuration
                ↓
        DUT Connection
                ↓
        Runtime Context
                ↓
        Action Registry
                ↓
        DSL Parser
                ↓
        DSL Executor
                ↓
        USB / Storage / System APIs
                ↓
        DUT
                ↓
        Logging / Reporting

Main Responsibilities:
    1. Accept a project directory from the command line.
    2. Load project configuration from:

           <project>/config/project.yaml

    3. Create the per-run logger.
    4. Connect to the DUT using BoardActions.
    5. Detect the DUT environment.
    6. Create one RuntimeContext for the complete test execution.
    7. Register all supported DSL APIs.
    8. Parse configured .tst files.
    9. Execute DSL APIs with variable parameters.
    10. Handle PASS / FAIL / BLOCKED results.
    11. Stop further execution when a storage safety condition is BLOCKED.
    12. Disconnect from the DUT safely.
    13. Generate one execution log for the complete run.

Runtime Context:
    A single RuntimeContext object is created for each EmbITE run.

    It allows one DSL API to dynamically pass information to another.

    Example:

        USB_DETECT
            ↓
        detects USB hardware topology

        USB_SELECT 1 2
            ↓
        stores selected USB devices

        RuntimeContext:
            PORT1 -> /dev/sda
            PORT2 -> /dev/sdc

        PARTITION_CREATE gpt 1 2G
            ↓
        dynamically discovers:
            PORT1 -> /dev/sda1
            PORT2 -> /dev/sdc1

        FILESYSTEM_CREATE ext4
            ↓
        automatically uses the partitions stored in RuntimeContext.

Storage Safety:
    Destructive storage operations are controlled through:

        storage:
          safety:
            allow_overwrite: false

    Default:
        allow_overwrite = false

    If existing device data is detected:
        - partition creation is blocked
        - filesystem creation is blocked
        - existing data is preserved
        - remaining dependent DSL operations are halted

    When allow_overwrite=true:
        - selected USB devices may be unmounted
        - existing partition/filesystem metadata may be replaced
        - only devices associated with USB_SELECT are allowed
        - unrelated system storage devices must never be modified

Usage:
    From the repository root:

        source .venv/bin/activate

        python -m src.embite projects/raspberry_pi5

Example project structure:

    projects/
    └── raspberry_pi5/
        ├── config/
        │   └── project.yaml
        ├── tests/
        │   ├── system.tst
        │   └── USB.tst
        └── report/
            └── runs/

Example USB.tst:

    USB_LIST
    USB_DETECT
    USB_SELECT 1 2

    STORAGE_INSPECT
    STORAGE_CHECK_MOUNT
    PARTITION_LIST

    PARTITION_CREATE gpt 1 2G
    FILESYSTEM_CREATE ext4

    STORAGE_MOUNT
    STORAGE_CHECK_MOUNT

    STORAGE_UNMOUNT
"""

import argparse
import getpass
import os
import shutil
import subprocess
import sys
from pathlib import Path

from board_actions.board_actions import BoardActions
from lib.hdmi import HDMI
from lib.network import NetworkValidation
from lib.serial import SerialValidation
from lib.pm import PowerManagement
from lib.storage import Storage
from lib.usb import USB
from utility.action_registry import ActionRegistry
from utility.config_manager import ConfigManager
from utility.executor import TestExecutor
from utility.logger import RunLogger
from utility.parser import TestParser
from utility.runtime_context import RuntimeContext
from utility.email_report import (
    send_run_report_email,
    write_html_report_file,
)
from utility.test_selection import (
    format_suite_help,
    resolve_test_files,
)


def open_html_report_file(
    html_path: str,
    *,
    windows_copy: str | None = None,
) -> None:
    """
    Open the HTML report in the default browser.

    On WSL, ``cmd start`` with UNC paths often fails — prefer
    ``windows_copy`` under C:\\Users\\... when provided.
    """

    if os.environ.get(
        "EMBITE_OPEN_HTML_REPORT",
        "1",
    ).strip().lower() in {
        "0",
        "false",
        "no",
        "off",
    }:
        return

    targets: list[Path] = []

    if windows_copy:
        win_file = Path(windows_copy)
        if win_file.is_file():
            targets.append(win_file)

    path = Path(html_path)
    if path.is_file():
        targets.append(path.resolve())

    if not targets:
        return

    open_target = targets[0]
    resolved = str(open_target)

    try:
        if os.environ.get("WSL_DISTRO_NAME"):
            if str(open_target).startswith("/mnt/c/"):
                win_path = resolved.replace(
                    "/mnt/c/",
                    "C:\\",
                ).replace(
                    "/",
                    "\\",
                )
            else:
                win_path = subprocess.check_output(
                    [
                        "wslpath",
                        "-w",
                        resolved,
                    ],
                    text=True,
                ).strip()

            subprocess.run(
                [
                    "powershell.exe",
                    "-NoProfile",
                    "-Command",
                    f"Start-Process -FilePath '{win_path}'",
                ],
                check=False,
            )
            return

        if sys.platform == "darwin":
            subprocess.run(
                ["open", resolved],
                check=False,
            )
            return

        if sys.platform == "win32":
            os.startfile(resolved)
            return

        subprocess.run(
            ["xdg-open", resolved],
            check=False,
        )
    except Exception:
        pass


def start_local_report_http_server(
    report_file: Path,
    *,
    port: int | None = None,
) -> str | None:
    """
    Serve ``embite_latest.html`` on http://localhost:PORT/ so Windows
    can open the report when file associations fail.
    """

    if os.environ.get(
        "EMBITE_REPORT_HTTP",
        "1",
    ).strip().lower() in {
        "0",
        "false",
        "no",
        "off",
    }:
        return None

    if not report_file.is_file():
        return None

    report_dir = report_file.parent.resolve()
    port_value = port

    if port_value is None:
        port_value = int(
            os.environ.get(
                "EMBITE_REPORT_HTTP_PORT",
                "8765",
            )
        )

    index_path = report_dir / "index.html"
    shutil.copy2(
        report_file,
        index_path,
    )

    subprocess.Popen(
        [
            sys.executable,
            "-m",
            "http.server",
            str(port_value),
            "--bind",
            "0.0.0.0",
        ],
        cwd=str(report_dir),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )

    return f"http://localhost:{port_value}/index.html"


def parse_cli(argument_list):
    """
    Parse EmbITE command-line arguments.
    """

    parser = argparse.ArgumentParser(
        prog="python -m src.embite",
        description=(
            "Run EmbITE validation for a project. "
            "Use --suite to run named test groups (USB, HDMI, OS, etc.)."
        ),
    )

    parser.add_argument(
        "project_path",
        help=(
            "Project directory containing config/project.yaml "
            "(e.g. projects/raspberry_pi5)"
        ),
    )

    parser.add_argument(
        "--suite",
        "-s",
        metavar="NAMES",
        help=(
            "Comma-separated suite names from project.yaml 'suites:' "
            "(example: os,hdmi or usb). Replaces the default 'tests:' list."
        ),
    )

    return parser.parse_args(argument_list)


def main():
    """
    Execute one complete EmbITE MVP project run.

    Command-line syntax:

        python -m src.embite <project_path> [--suite NAMES]

    Examples:

        python -m src.embite projects/raspberry_pi5
        python -m src.embite projects/raspberry_pi5 --suite hdmi
        python -m src.embite projects/raspberry_pi5 --suite os,hdmi
        python -m src.embite projects/raspberry_pi5 --suite all

    Execution Flow:
        1. Validate command-line arguments.
        2. Resolve the project directory.
        3. Load project.yaml.
        4. Initialize logging.
        5. Read DUT connection details.
        6. Prompt for password if configured.
        7. Connect to DUT.
        8. Detect DUT environment.
        9. Create shared RuntimeContext.
        10. Initialize ActionRegistry.
        11. Register USB DSL APIs.
        12. Register Storage DSL APIs.
        13. Parse each configured test file.
        14. Execute DSL APIs.
        15. Log PASS / FAIL / BLOCKED results.
        16. Halt dependent execution on BLOCKED safety conditions.
        17. Disconnect DUT.
        18. Close report log.

    Overall Status:
        PASS:
            All executed DSL APIs passed.

        FAIL:
            One or more DSL APIs failed due to execution/runtime errors.

        BLOCKED:
            Execution was intentionally stopped by an EmbITE safety rule.

            Example:
                Existing storage data detected while:

                    allow_overwrite: false
    """

    # ==========================================================
    # COMMAND-LINE
    # ==========================================================

    cli_args = parse_cli(
        sys.argv[1:]
    )

    project_path = Path(
        cli_args.project_path
    )

    # Every EmbITE project has its own project.yaml.
    config_path = (
        project_path
        / "config"
        / "project.yaml"
    )

    # ==========================================================
    # LOAD PROJECT CONFIGURATION
    # ==========================================================

    config_manager = ConfigManager(
        config_path
    )

    config = config_manager.load()

    # ----------------------------------------------------------
    # Project metadata
    # ----------------------------------------------------------

    project_config = (
        config.get(
            "project",
            {},
        )
        or {}
    )

    # ----------------------------------------------------------
    # DUT configuration
    # ----------------------------------------------------------

    dut_config = (
        config.get(
            "dut",
            {},
        )
        or {}
    )

    dut_host_override = os.environ.get(
        "EMBITE_DUT_HOST",
        "",
    ).strip()

    dut_user_override = os.environ.get(
        "EMBITE_DUT_USERNAME",
        "",
    ).strip()

    if dut_host_override or dut_user_override:

        dut_config = dict(
            dut_config
        )

        connection_override = dict(
            dut_config.get(
                "connection",
                {},
            )
            or {}
        )

        if dut_host_override:
            connection_override[
                "host"
            ] = dut_host_override

        if dut_user_override:
            connection_override[
                "username"
            ] = dut_user_override

        dut_config[
            "connection"
        ] = connection_override

    # ----------------------------------------------------------
    # Test files
    #
    # Example:
    #
    # tests:
    #   - tests/system.tst
    #   - tests/USB.tst
    # ----------------------------------------------------------

    try:
        tests_config, tests_selection_label = resolve_test_files(
            config,
            cli_args.suite,
        )
    except ValueError as exc:
        print(str(exc))
        suites = config.get("suites") or {}
        if suites:
            print("\nDefined suites in project.yaml:\n")
            print(format_suite_help(suites))
        raise SystemExit(2) from exc

    # ----------------------------------------------------------
    # Reporting configuration
    # ----------------------------------------------------------

    reporting_config = (
        config.get(
            "reporting",
            {},
        )
        or {}
    )

    # ----------------------------------------------------------
    # Storage safety configuration
    #
    # Example:
    #
    # storage:
    #   safety:
    #     allow_overwrite: false
    # ----------------------------------------------------------

    storage_config = (
        config.get(
            "storage",
            {},
        )
        or {}
    )

    hdmi_config = (
        config.get(
            "hdmi",
            {},
        )
        or {}
    )

    hdmi_ports_override = os.environ.get(
        "EMBITE_HDMI_EXPECTED_PORTS",
        "",
    ).strip().lower()

    if hdmi_ports_override in {
        "skip",
        "any",
        "none",
        "off",
    }:
        hdmi_config = dict(
            hdmi_config
        )
        hdmi_config.pop(
            "expected_ports",
            None,
        )
        hdmi_config[
            "strict_port_count"
        ] = False
    elif hdmi_ports_override.isdigit():
        hdmi_config = dict(
            hdmi_config
        )
        hdmi_config[
            "expected_ports"
        ] = int(
            hdmi_ports_override
        )

    hdmi_strict_override = os.environ.get(
        "EMBITE_HDMI_STRICT_PORTS",
        "",
    ).strip().lower()

    if hdmi_strict_override in {
        "0",
        "false",
        "no",
        "off",
    }:
        hdmi_config = dict(
            hdmi_config
        )
        hdmi_config[
            "strict_port_count"
        ] = False
    elif hdmi_strict_override in {
        "1",
        "true",
        "yes",
        "on",
    }:
        hdmi_config = dict(
            hdmi_config
        )
        hdmi_config[
            "strict_port_count"
        ] = True

    pm_config = (
        config.get(
            "pm",
            {},
        )
        or {}
    )

    network_config = (
        config.get(
            "network",
            {},
        )
        or {}
    )

    serial_config = (
        config.get(
            "serial",
            {},
        )
        or {}
    )

    host_serial_override = os.environ.get(
        "EMBITE_HOST_SERIAL_PORT",
        "",
    ).strip()

    if host_serial_override:
        serial_config = dict(
            serial_config,
        )
        serial_config[
            "host_port"
        ] = host_serial_override

    # Use configured project name.
    #
    # If absent, use the project directory name.
    project_name = project_config.get(
        "name",
        project_path.name,
    )

    # ==========================================================
    # REPORTING / LOGGER CONFIGURATION
    # ==========================================================

    reporting_enabled = bool(
        reporting_config.get(
            "enabled",
            False,
        )
    )

    reporting_console = bool(
        reporting_config.get(
            "console",
            True,
        )
    )

    # Example:
    #
    # projects/raspberry_pi5/report/runs/
    #
    report_directory = (
        project_path
        / reporting_config.get(
            "directory",
            "report/runs",
        )
    )

    # RunLogger automatically creates the report directory
    # if reporting is enabled.
    #
    # One log file is created for the complete EmbITE run.
    logger = RunLogger(
        project_name=project_name,
        report_directory=report_directory,
        enabled=reporting_enabled,
        console=reporting_console,
    )

    # ==========================================================
    # RUNTIME STATE
    # ==========================================================

    board = None

    connection_established = False

    overall_status = "PASS"

    connection_config_early = (
        dut_config.get(
            "connection",
            {},
        )
        or {}
    )

    run_report = {
        "project_name": project_name,
        "tests_selection_label": tests_selection_label,
        "connection_host": connection_config_early.get(
            "host",
            "unknown",
        ),
        "board_profile_text": "",
        "test_runs": [],
        "overall_status": "PASS",
    }

    log_path_for_email = None

    try:

        # ======================================================
        # EXECUTION START
        # ======================================================

        logger.info(
            "EmbITE MVP execution started"
        )

        logger.info(
            f"Project: {project_name}"
        )

        logger.info(
            f"Project path: {project_path}"
        )

        logger.info(
            f"Configuration: {config_path}"
        )

        logger.info(
            f"Test selection: {tests_selection_label}"
        )

        for test_entry in tests_config:
            logger.info(
                f"  - {test_entry}"
            )

        if logger.log_path:

            logger.info(
                f"Report log: {logger.log_path}"
            )

        # ======================================================
        # STORAGE SAFETY POLICY
        # ======================================================

        safety = (
            storage_config.get(
                "safety",
                {},
            )
            or {}
        )

        # IMPORTANT:
        #
        # Default must always remain False.
        #
        # A missing configuration must never enable
        # destructive storage operations.
        allow_overwrite = safety.get(
            "allow_overwrite",
            False,
        )

        logger.info(
            "Storage allow_overwrite: "
            f"{allow_overwrite}"
        )

        # ======================================================
        # DUT CONNECTION CONFIGURATION
        # ======================================================

        connection_config = (
            dut_config.get(
                "connection",
                {},
            )
            or {}
        )

        password = None

        # Password is intentionally not stored in RuntimeContext
        # or written to any report.
        if connection_config.get(
            "password_prompt",
            False,
        ):

            password = os.environ.get(
                "EMBITE_DUT_PASSWORD",
            )

            if not password:
                password = getpass.getpass(
                    "DUT password: "
                )

        # ======================================================
        # BOARD ACTIONS
        # ======================================================

        board = BoardActions(
            dut_config=dut_config,
            password=password,
        )

        logger.info(
            "DUT: "
            + str(
                dut_config.get(
                    "name",
                    dut_config.get(
                        "platform",
                        "unknown",
                    ),
                )
            )
        )

        logger.info(
            "Connection: "
            + str(
                connection_config.get(
                    "type",
                    "unknown",
                )
            )
            + " -> "
            + str(
                connection_config.get(
                    "host",
                    "unknown",
                )
            )
        )

        # ======================================================
        # CONNECT TO DUT
        # ======================================================

        board.connect()

        connection_established = True

        logger.pass_result(
            "DUT connection established"
        )

        # ======================================================
        # DETECT DUT ENVIRONMENT
        # ======================================================

        environment = (
            board.detect_environment()
        )

        logger.info(
            f"Detected environment: {environment}"
        )

        # ======================================================
        # DUT BOARD PROFILE (report header)
        # ======================================================

        logger.info(
            "===== DUT board profile ====="
        )

        logger.info(
            f"project_dut_name={dut_config.get('name', 'unknown')}"
        )

        logger.info(
            f"project_platform={dut_config.get('platform', 'unknown')}"
        )

        logger.info(
            f"connection_host={connection_config.get('host', 'unknown')}"
        )

        profile_text = ""

        try:

            profile_text = board.get_board_profile()
            run_report["board_profile_text"] = profile_text

            for line in profile_text.splitlines():

                logger.info(line)

        except Exception as exc:

            logger.warning(
                f"Board profile collection warning: {exc}"
            )

        logger.info(
            "===== End board profile ====="
        )

        # ======================================================
        # CREATE SHARED RUNTIME CONTEXT
        # ======================================================

        # One RuntimeContext exists for the entire run.
        #
        # All DSL libraries receive the same object.
        #
        # This allows information discovered by one API
        # to be reused by subsequent APIs.
        #
        # Example:
        #
        # USB_DETECT
        #     ↓
        # USB_SELECT 1 2
        #     ↓
        # RuntimeContext
        #     PORT1 -> /dev/sda
        #     PORT2 -> /dev/sdc
        #
        runtime_context = RuntimeContext()

        # ======================================================
        # ACTION REGISTRY
        # ======================================================

        # ActionRegistry automatically contains the
        # system-level DSL APIs:
        #
        # GET_HOSTNAME
        # GET_IP_ADDRESS
        # GET_OS
        # GET_KERNEL
        # GET_ARCHITECTURE
        # GET_MEMORY
        #
        action_registry = ActionRegistry(
            board
        )

        # ======================================================
        # USB VALIDATION LIBRARY
        # ======================================================

        usb = USB(
            board_actions=board,
            runtime_context=runtime_context,
        )

        # ======================================================
        # STORAGE VALIDATION LIBRARY
        # ======================================================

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

        # ======================================================
        # REGISTER USB DSL APIs
        # ======================================================

        # USB_LIST
        #
        # Lists connected USB devices and metadata.
        action_registry.register(
            "USB_LIST",
            usb.list_devices,
        )

        action_registry.register(
            "USB_PERIPHERALS",
            usb.peripherals,
        )

        # USB_DETECT
        #
        # Detects occupied USB topology/hardware ports
        # and stores discovered information into
        # RuntimeContext.
        action_registry.register(
            "USB_DETECT",
            usb.detect_ports,
        )

        # USB_SELECT <port1> [port2] [port3] ...
        #
        # Examples:
        #
        # USB_SELECT 1
        # USB_SELECT 1 2
        # USB_SELECT 1 2 3
        #
        # Only the selected USB ports are allowed to
        # participate in later storage operations.
        action_registry.register(
            "USB_SELECT",
            usb.select_ports,
        )

        # ======================================================
        # REGISTER STORAGE DSL APIs
        # ======================================================

        # STORAGE_INSPECT
        #
        # Safely inspect selected storage devices.
        action_registry.register(
            "STORAGE_INSPECT",
            storage.inspect,
        )

        # STORAGE_CHECK_MOUNT
        #
        # Detect existing automount/manual mount state.
        action_registry.register(
            "STORAGE_CHECK_MOUNT",
            storage.check_mount,
        )

        # STORAGE_UNMOUNT
        #
        # Unmount selected storage partitions.
        action_registry.register(
            "STORAGE_UNMOUNT",
            storage.unmount,
        )

        # STORAGE_MOUNT
        #
        # Dynamically creates mount points such as:
        #
        # /mnt/embite/PORT1/partition1/mountpoint1
        #
        action_registry.register(
            "STORAGE_MOUNT",
            storage.mount,
        )

        # PARTITION_LIST
        #
        # Lists partitions belonging only to the
        # selected USB storage devices.
        action_registry.register(
            "PARTITION_LIST",
            storage.list_partitions,
        )

        # PARTITION_CREATE <table> <number> <size>
        #
        # Example:
        #
        # PARTITION_CREATE gpt 1 2G
        #
        action_registry.register(
            "PARTITION_CREATE",
            storage.create_partition,
        )

        # FILESYSTEM_DETECT
        #
        # Detect filesystems on selected partitions.
        action_registry.register(
            "FILESYSTEM_DETECT",
            storage.detect_filesystem,
        )

        # FILESYSTEM_CREATE <filesystem>
        #
        # Example:
        #
        # FILESYSTEM_CREATE ext4
        #
        action_registry.register(
            "FILESYSTEM_CREATE",
            storage.create_filesystem,
        )

        # ======================================================
        # REGISTER HDMI DSL APIs
        # ======================================================

        action_registry.register(
            "HDMI_LIST",
            hdmi.list_ports,
        )

        action_registry.register(
            "HDMI_DETECT",
            hdmi.detect_ports,
        )

        action_registry.register(
            "HDMI_SELECT",
            hdmi.select_ports,
        )

        action_registry.register(
            "HDMI_STATUS",
            hdmi.status,
        )

        action_registry.register(
            "HDMI_EDID",
            hdmi.edid,
        )

        action_registry.register(
            "HDMI_MODES",
            hdmi.modes,
        )

        action_registry.register(
            "HDMI_CURRENT_MODE",
            hdmi.current_mode,
        )

        action_registry.register(
            "HDMI_SET_MODE",
            hdmi.set_mode,
        )

        action_registry.register(
            "HDMI_AUDIO",
            hdmi.audio,
        )

        action_registry.register(
            "HDMI_SIGNAL",
            hdmi.signal,
        )

        action_registry.register(
            "HDMI_EDID_DUMP",
            hdmi.edid_dump,
        )

        action_registry.register(
            "HDMI_TIMING",
            hdmi.timing,
        )

        action_registry.register(
            "HDMI_BANDWIDTH",
            hdmi.bandwidth,
        )

        action_registry.register(
            "HDMI_LINK_INFO",
            hdmi.link_info,
        )

        action_registry.register(
            "HDMI_AUDIO_DETAIL",
            hdmi.audio_detail,
        )

        # ======================================================
        # POWER MANAGEMENT (PM) DSL
        # ======================================================

        action_registry.register(
            "PM_LIST",
            pm.list_capabilities,
        )

        action_registry.register(
            "PM_DETECT",
            pm.detect,
        )

        action_registry.register(
            "PM_CPU_INFO",
            pm.cpu_info,
        )

        action_registry.register(
            "PM_CPU_IDLE",
            pm.cpu_idle,
        )

        action_registry.register(
            "PM_THERMAL",
            pm.thermal,
        )

        action_registry.register(
            "PM_THROTTLE",
            pm.throttle,
        )

        action_registry.register(
            "PM_POWER_SUPPLY",
            pm.power_supply,
        )

        action_registry.register(
            "PM_SUSPEND_INFO",
            pm.suspend_info,
        )

        # ======================================================
        # NETWORK / ETHERNET DSL
        # ======================================================

        action_registry.register(
            "NET_CAPABILITIES",
            net.capabilities,
        )

        action_registry.register(
            "NET_LIST",
            net.list_interfaces,
        )

        action_registry.register(
            "NET_DETECT",
            net.detect,
        )

        action_registry.register(
            "NET_SELECT",
            net.select_interfaces,
        )

        action_registry.register(
            "NET_STATUS",
            net.status,
        )

        action_registry.register(
            "NET_ADDRESSES",
            net.addresses,
        )

        action_registry.register(
            "NET_ETHTOOL",
            net.ethtool_info,
        )

        action_registry.register(
            "NET_STATS",
            net.statistics,
        )

        action_registry.register(
            "NET_ROUTES",
            net.routes,
        )

        action_registry.register(
            "NET_GATEWAY",
            net.gateway,
        )

        action_registry.register(
            "NET_DNS",
            net.dns,
        )

        action_registry.register(
            "NET_PING",
            net.ping_check,
        )

        # ======================================================
        # SERIAL / UART DSL (read-only)
        # ======================================================

        action_registry.register(
            "SERIAL_CAPABILITIES",
            serial.capabilities,
        )

        action_registry.register(
            "SERIAL_LIST",
            serial.list_ports,
        )

        action_registry.register(
            "SERIAL_DETECT",
            serial.detect_ports,
        )

        action_registry.register(
            "SERIAL_SELECT",
            serial.select_ports,
        )

        action_registry.register(
            "SERIAL_STATUS",
            serial.status,
        )

        # ======================================================
        # DSL PARSER AND EXECUTOR
        # ======================================================

        parser = TestParser()

        executor = TestExecutor(
            action_registry
        )

        # When a safety-related action becomes BLOCKED,
        # remaining dependent test execution must stop.
        halt_execution = False

        # ======================================================
        # EXECUTE CONFIGURED TEST FILES
        # ======================================================

        for test_entry in tests_config:

            if halt_execution:
                break

            # Example:
            #
            # projects/raspberry_pi5/tests/USB.tst
            #
            test_file = (
                project_path
                / test_entry
            )

            logger.info(
                f"Test file: {test_file}"
            )

            # --------------------------------------------------
            # Parse DSL
            # --------------------------------------------------

            actions = parser.parse(
                test_file
            )

            if not actions:

                logger.warning(
                    f"No actions found in {test_file}"
                )

                continue

            # Log DSL before execution.
            #
            # Example:
            #
            # DSL: USB_SELECT 1 2
            # DSL: PARTITION_CREATE gpt 1 2G
            #
            for action in actions:

                logger.info(
                    f"DSL: {action['raw']}"
                )

            # --------------------------------------------------
            # Execute parsed DSL
            # --------------------------------------------------

            results = executor.execute(
                actions
            )

            run_report["test_runs"].append(
                {
                    "file": str(test_file),
                    "results": results,
                }
            )

            # ==================================================
            # PROCESS DSL RESULTS
            # ==================================================

            for result in results:

                action_display = result.get(
                    "raw",
                    result["action"],
                )

                status = result[
                    "status"
                ]

                # ==============================================
                # PASS
                # ==============================================

                if status == "PASS":

                    logger.pass_result(
                        f"{action_display} -> "
                        f"{result.get('result', '')}"
                    )

                # ==============================================
                # BLOCKED
                # ==============================================

                elif status == "BLOCKED":

                    # BLOCKED does not necessarily mean that
                    # the framework itself failed.
                    #
                    # It means a safety rule intentionally
                    # prevented the requested operation.
                    if overall_status == "PASS":

                        overall_status = (
                            "BLOCKED"
                        )

                    logger.blocked(
                        f"{action_display} -> "
                        f"{result.get('error', '')}"
                    )

                    logger.blocked(
                        "Execution halted. "
                        "Remaining DSL actions will not run "
                        "until the safety condition is resolved."
                    )

                    halt_execution = True

                # ==============================================
                # FAIL
                # ==============================================

                else:

                    overall_status = "FAIL"

                    logger.fail_result(
                        f"{action_display} -> "
                        f"{result.get('error', '')}"
                    )

        # ======================================================
        # COMPLETE EXECUTION
        # ======================================================

        logger.info(
            f"Overall status: {overall_status}"
        )

    # ==========================================================
    # TOP-LEVEL EXECUTION ERROR
    # ==========================================================

    except Exception as exc:

        overall_status = "FAIL"

        logger.exception(
            str(exc)
        )

        # Re-raise so command line / CI also receives
        # the execution failure.
        raise

    # ==========================================================
    # CLEANUP
    # ==========================================================

    finally:

        # Disconnect only when the connection was
        # successfully established.
        if board and connection_established:

            try:

                board.disconnect()

                logger.info(
                    "DUT disconnected"
                )

            except Exception as exc:

                # Disconnect issues should be logged,
                # but should not hide the original result.
                logger.warning(
                    "DUT disconnect warning: "
                    f"{exc}"
                )

        logger.info(
            f"Final status: {overall_status}"
        )

        log_path_for_email = logger.log_path

        run_report["overall_status"] = overall_status

        logger.close()

        html_report_path = None

        if log_path_for_email:

            try:

                html_report_path = write_html_report_file(
                    run_report,
                    Path(log_path_for_email),
                    project_root=project_path,
                )

                download_path = run_report.get(
                    "html_download_path",
                )

                print(
                    "HTML per-run file (gitignored): "
                    f"{Path(html_report_path).resolve()}",
                    file=sys.stdout,
                )

                suite_download = run_report.get(
                    "html_suite_download_path",
                )
                windows_copy = run_report.get(
                    "html_windows_path",
                )

                if windows_copy:
                    print(
                        "HTML report (Windows — double-click): "
                        f"{windows_copy}",
                        file=sys.stdout,
                    )
                    print(
                        "Or run: "
                        f"{Path(windows_copy).with_name('EmbITE_open_report.bat')}",
                        file=sys.stdout,
                    )

                if download_path:
                    print(
                        "HTML report (WSL path): "
                        f"{download_path}",
                        file=sys.stdout,
                    )

                if (
                    suite_download
                    and suite_download != download_path
                ):
                    print(
                        "HTML suite copy: "
                        f"{suite_download}",
                        file=sys.stdout,
                    )

                export_dir = run_report.get(
                    "html_export_directory",
                )

                if export_dir:
                    print(
                        "HTML export folder: "
                        f"{export_dir}",
                        file=sys.stdout,
                    )

                open_html_report_file(
                    str(download_path or ""),
                    windows_copy=windows_copy,
                )

                if download_path:
                    report_url = (
                        start_local_report_http_server(
                            Path(download_path),
                        )
                    )

                    if report_url:
                        print(
                            "HTML in browser (paste if needed): "
                            f"{report_url}",
                            file=sys.stdout,
                        )
                        subprocess.run(
                            [
                                "powershell.exe",
                                "-NoProfile",
                                "-Command",
                                f"Start-Process '{report_url}'",
                            ],
                            check=False,
                        )

            except Exception as exc:

                print(
                    f"HTML report write failed: {exc}",
                    file=sys.stderr,
                )

        email_config = config.get("email") or {}

        if not email_config:

            email_config = (
                reporting_config.get(
                    "email",
                    {},
                )
                or {}
            )

        if email_config.get("enabled"):

            try:

                email_status = send_run_report_email(
                    email_config,
                    run_report,
                    log_path_for_email,
                    html_report_path,
                )

                print(
                    email_status,
                    file=sys.stdout,
                )

            except Exception as exc:

                print(
                    f"Email report failed: {exc}",
                    file=sys.stderr,
                )


# ==============================================================
# PYTHON MODULE ENTRY POINT
# ==============================================================

if __name__ == "__main__":
    main()
