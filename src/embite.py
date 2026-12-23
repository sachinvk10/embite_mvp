"""
EmbITE MVP - CLI entry point.

Core execution lives in ``src.embite_engine`` (shared with pytest).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from src.embite_engine import TransportPolicyError, run_embite_project
from utility.config_manager import ConfigManager
from utility.email_report import (
    send_run_report_email,
    write_html_report_file,
)
from utility.test_selection import format_suite_help


def open_html_report_file(
    html_path: str,
    *,
    windows_copy: str | None = None,
) -> None:
    if os.environ.get(
        "EMBITE_OPEN_HTML_REPORT",
        "1",
    ).strip().lower() in {"0", "false", "no", "off"}:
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
    resolved = str(open_target.resolve())

    try:
        if os.environ.get("WSL_DISTRO_NAME"):
            if str(open_target).startswith("/mnt/c/"):
                win_path = resolved.replace("/mnt/c/", "C:\\").replace("/", "\\")
            else:
                win_path = subprocess.check_output(
                    ["wslpath", "-w", resolved],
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
            subprocess.run(["open", resolved], check=False)
            return
        if sys.platform == "win32":
            os.startfile(resolved)
            return
        subprocess.run(["xdg-open", resolved], check=False)
    except Exception:
        pass


def start_local_report_http_server(
    report_file: Path,
    *,
    port: int | None = None,
) -> str | None:
    if os.environ.get(
        "EMBITE_REPORT_HTTP",
        "1",
    ).strip().lower() in {"0", "false", "no", "off"}:
        return None
    if not report_file.is_file():
        return None

    report_dir = report_file.parent.resolve()
    port_value = port or int(os.environ.get("EMBITE_REPORT_HTTP_PORT", "8765"))
    shutil.copy2(report_file, report_dir / "index.html")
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


def finalize_cli_reports(
    run_result,
    *,
    project_path: Path,
) -> None:
    """HTML report, browser open, optional email (CLI only)."""

    run_report = run_result.run_report
    run_report["overall_status"] = run_result.overall_status
    config = run_result.config
    reporting_config = config.get("reporting", {}) or {}
    log_path_for_email = run_result.logger.log_path

    html_report_path = None
    if log_path_for_email:
        try:
            html_report_path = write_html_report_file(
                run_report,
                Path(log_path_for_email),
                project_root=project_path,
            )
            download_path = run_report.get("html_download_path")
            print(
                "HTML per-run file (gitignored): "
                f"{Path(html_report_path).resolve()}",
                file=sys.stdout,
            )
            windows_copy = run_report.get("html_windows_path")
            if windows_copy:
                print(
                    "HTML report (Windows — double-click): "
                    f"{windows_copy}",
                    file=sys.stdout,
                )
            if download_path:
                print(
                    "HTML report (WSL path): " f"{download_path}",
                    file=sys.stdout,
                )
            open_html_report_file(
                str(download_path or ""),
                windows_copy=windows_copy,
            )
            if download_path:
                report_url = start_local_report_http_server(Path(download_path))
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
            print(f"HTML report write failed: {exc}", file=sys.stderr)

    email_config = config.get("email") or reporting_config.get("email") or {}
    if email_config.get("enabled"):
        try:
            print(
                send_run_report_email(
                    email_config,
                    run_report,
                    log_path_for_email,
                    html_report_path,
                ),
                file=sys.stdout,
            )
        except Exception as exc:
            print(f"Email report failed: {exc}", file=sys.stderr)


def main():
    cli_args = parse_cli(sys.argv[1:])
    project_path = Path(cli_args.project_path)

    try:
        run_result = run_embite_project(
            project_path,
            cli_args.suite,
            interactive_password=True,
        )
    except ValueError as exc:
        print(str(exc))
        config = ConfigManager(
            project_path / "config" / "project.yaml",
        ).load()
        suites = config.get("suites") or {}
        if suites:
            print("\nDefined suites in project.yaml:\n")
            print(format_suite_help(suites))
        raise SystemExit(2) from exc
    except TransportPolicyError as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(2) from exc

    finalize_cli_reports(run_result, project_path=project_path.resolve())

    if run_result.overall_status != "PASS":
        raise SystemExit(1)


if __name__ == "__main__":
    main()