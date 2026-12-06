"""
EmbITE MVP - Email run reports

Sends an organized summary after each run. Addresses and SMTP settings
come from project.yaml only (not hard-coded in code).

SMTP password: set environment variable EMBITE_SMTP_PASSWORD (never commit).
"""

from __future__ import annotations

import mimetypes
import os
import smtplib
import ssl
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from utility.report_html import (
    collect_usb_inventory_from_runs,
    html_board_profile_table,
    html_hdmi_summary_section,
    html_network_summary_section,
    html_pm_summary_section,
    html_usb_inventory_section,
    summarize_hdmi_list_for_report,
    summarize_net_action_for_report,
    summarize_pm_action_for_report,
    summarize_usb_action_for_report,
)


def _normalize_addresses(value) -> list[str]:
    if value is None:
        return []

    if isinstance(value, str):
        parts = value.split(",")
    elif isinstance(value, list):
        parts = value
    else:
        return []

    addresses = []

    for part in parts:
        address = str(part).strip()
        if address and address not in addresses:
            addresses.append(address)

    return addresses


def _status_counts(test_runs: list[dict]) -> dict[str, int]:
    counts = {
        "PASS": 0,
        "FAIL": 0,
        "BLOCKED": 0,
    }

    for test_run in test_runs:
        for result in test_run.get("results", []):
            status = result.get("status", "")
            if status in counts:
                counts[status] += 1

    return counts


def _escape_html(text: str) -> str:
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _status_banner_class(status: str) -> str:
    mapping = {
        "PASS": "banner-pass",
        "FAIL": "banner-fail",
        "BLOCKED": "banner-blocked",
    }
    return mapping.get(status, "banner-unknown")


def _row_status_class(status: str) -> str:
    mapping = {
        "PASS": "status-pass",
        "FAIL": "status-fail",
        "BLOCKED": "status-blocked",
    }
    return mapping.get(status, "")


def build_html_report_document(
    run_report: dict[str, Any],
) -> str:
    """Full standalone HTML report (saved to disk and attached to email)."""

    project = run_report.get("project_name", "unknown")
    status = run_report.get("overall_status", "UNKNOWN")
    selection = run_report.get("tests_selection_label", "")
    host = run_report.get("connection_host", "")
    profile = run_report.get("board_profile_text", "")
    test_runs = run_report.get("test_runs", [])
    counts = _status_counts(test_runs)
    generated = run_report.get(
        "generated_at",
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )
    log_name = run_report.get("log_filename", "")

    usb_devices = collect_usb_inventory_from_runs(
        test_runs
    )
    usb_inventory_html = html_usb_inventory_section(
        usb_devices
    )
    has_usb_inventory = bool(usb_devices)

    profile_table_html = html_board_profile_table(
        profile
    )

    pm_summary_html = html_pm_summary_section(
        test_runs
    )
    has_pm_section = bool(pm_summary_html)

    hdmi_summary_html = html_hdmi_summary_section(
        test_runs
    )
    has_hdmi_section = bool(hdmi_summary_html)

    network_summary_html = html_network_summary_section(
        test_runs
    )
    has_network_section = bool(network_summary_html)

    test_sections = []

    for test_run in test_runs:
        rows = []

        for result in test_run.get("results", []):
            action = _escape_html(
                str(
                    result.get(
                        "raw",
                        result.get("action", ""),
                    )
                )
            )
            result_status = str(result.get("status", ""))
            row_class = _row_status_class(result_status)

            if result_status == "PASS":
                detail = result.get("result", "")
            else:
                detail = result.get("error", "")

            usb_summary = summarize_usb_action_for_report(
                result,
                has_usb_inventory,
            )
            pm_summary = summarize_pm_action_for_report(
                result,
                has_pm_section,
            )
            hdmi_summary = summarize_hdmi_list_for_report(
                result,
                has_hdmi_section,
            )
            net_summary = summarize_net_action_for_report(
                result,
                has_network_section,
            )

            if usb_summary is not None:
                detail_html = usb_summary
            elif pm_summary is not None:
                detail_html = pm_summary
            elif net_summary is not None:
                detail_html = net_summary
            elif hdmi_summary is not None:
                detail_html = hdmi_summary
            else:
                detail_html = _escape_html(
                    str(detail or "")
                ).replace("\n", "<br>")

            rows.append(
                "<tr class='"
                + row_class
                + "'><td><span class='pill "
                + row_class
                + "'>"
                + _escape_html(result_status)
                + "</span></td><td><code>"
                + action
                + "</code></td><td class='detail'>"
                + detail_html
                + "</td></tr>"
            )

        table_rows = (
            "\n".join(rows)
            if rows
            else "<tr><td colspan='3'>No actions executed.</td></tr>"
        )

        test_sections.append(
            "<section class='test-block'>"
            "<h3>"
            + _escape_html(str(test_run.get("file", "")))
            + "</h3>"
            "<table><thead><tr>"
            "<th>Status</th><th>Action</th><th>Details</th>"
            "</tr></thead><tbody>"
            + table_rows
            + "</tbody></table></section>"
        )

    tests_html = (
        "\n".join(test_sections)
        if test_sections
        else "<p>No test files were executed.</p>"
    )

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8"/>
<meta name="viewport" content="width=device-width, initial-scale=1"/>
<title>EmbITE report — {_escape_html(project)} ({_escape_html(status)})</title>
<style>
  :root {{
    --bg: #f4f6f9;
    --card: #ffffff;
    --text: #1a1d23;
    --muted: #5c6370;
    --border: #dde1e8;
    --pass: #0d7a45;
    --pass-bg: #e6f6ee;
    --fail: #b42318;
    --fail-bg: #fdecea;
    --blocked: #b54708;
    --blocked-bg: #fff4e5;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: "Segoe UI", system-ui, sans-serif;
    background: var(--bg);
    color: var(--text);
    line-height: 1.45;
  }}
  .wrap {{ max-width: 1080px; margin: 0 auto; padding: 24px 20px 48px; }}
  header {{ margin-bottom: 20px; }}
  header h1 {{ margin: 0 0 4px; font-size: 1.65rem; }}
  header p {{ margin: 0; color: var(--muted); font-size: 0.95rem; }}
  .banner {{
    border-radius: 10px;
    padding: 18px 22px;
    margin-bottom: 22px;
    font-size: 1.1rem;
    font-weight: 600;
  }}
  .banner-pass {{ background: var(--pass-bg); color: var(--pass); border: 1px solid #9ed9b8; }}
  .banner-fail {{ background: var(--fail-bg); color: var(--fail); border: 1px solid #f5b4ae; }}
  .banner-blocked {{ background: var(--blocked-bg); color: var(--blocked); border: 1px solid #f5c48a; }}
  .banner-unknown {{ background: #eef1f6; color: var(--muted); border: 1px solid var(--border); }}
  .grid {{
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(220px, 1fr));
    gap: 14px;
    margin-bottom: 22px;
  }}
  .card {{
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 14px 16px;
  }}
  .card .label {{ font-size: 0.78rem; text-transform: uppercase; letter-spacing: 0.04em; color: var(--muted); }}
  .card .value {{ font-size: 1.05rem; margin-top: 4px; word-break: break-word; }}
  .metrics {{ display: flex; gap: 12px; flex-wrap: wrap; }}
  .metric {{
    flex: 1;
    min-width: 90px;
    text-align: center;
    padding: 12px;
    border-radius: 8px;
    border: 1px solid var(--border);
    background: var(--card);
  }}
  .metric strong {{ display: block; font-size: 1.4rem; }}
  .metric span {{ color: var(--muted); font-size: 0.85rem; }}
  section {{ margin-top: 26px; }}
  section > h2 {{
    font-size: 1.15rem;
    margin: 0 0 12px;
    padding-bottom: 6px;
    border-bottom: 2px solid var(--border);
  }}
  section h3 {{
    font-size: 1rem;
    margin: 16px 0 8px;
    color: var(--text);
  }}
  .profile-table th {{
    width: 28%;
    font-weight: 600;
    background: #f7f9fc;
    text-transform: none;
    letter-spacing: normal;
    font-size: 0.9rem;
  }}
  .muted {{ color: var(--muted); }}
  .usb-device {{
    margin-bottom: 18px;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 10px;
    padding: 12px 14px;
  }}
  .usb-device h4 {{ margin: 0 0 10px; font-size: 0.95rem; }}
  .meta-table th {{
    width: 34%;
    font-weight: 600;
    background: #f7f9fc;
    text-transform: none;
    letter-spacing: normal;
    font-size: 0.85rem;
  }}
  .test-block {{ margin-bottom: 20px; }}
  .test-block h3 {{
    font-size: 0.95rem;
    font-weight: 600;
    margin: 0 0 8px;
    color: var(--muted);
  }}
  table {{
    width: 100%;
    border-collapse: collapse;
    background: var(--card);
    border: 1px solid var(--border);
    border-radius: 8px;
    overflow: hidden;
    font-size: 0.9rem;
  }}
  th, td {{ padding: 10px 12px; text-align: left; vertical-align: top; border-bottom: 1px solid var(--border); }}
  th {{ background: #eef1f6; font-size: 0.8rem; text-transform: uppercase; letter-spacing: 0.03em; }}
  tr:last-child td {{ border-bottom: none; }}
  tr.status-pass {{ background: #f7fcfa; }}
  tr.status-fail {{ background: #fff9f8; }}
  tr.status-blocked {{ background: #fffbf5; }}
  td.detail {{ max-width: 520px; word-break: break-word; }}
  code {{ font-family: ui-monospace, monospace; font-size: 0.86em; }}
  .pill {{
    display: inline-block;
    padding: 2px 8px;
    border-radius: 999px;
    font-size: 0.75rem;
    font-weight: 600;
  }}
  .pill.status-pass {{ background: var(--pass-bg); color: var(--pass); }}
  .pill.status-fail {{ background: var(--fail-bg); color: var(--fail); }}
  .pill.status-blocked {{ background: var(--blocked-bg); color: var(--blocked); }}
  footer {{
    margin-top: 32px;
    padding-top: 14px;
    border-top: 1px solid var(--border);
    color: var(--muted);
    font-size: 0.85rem;
  }}
</style>
</head>
<body>
<div class="wrap">
<header>
  <h1>EmbITE validation report</h1>
  <p>Hardware validation summary for device-under-test runs</p>
</header>
<div class="banner {_status_banner_class(status)}">Overall result: {_escape_html(status)}</div>
<div class="grid">
  <div class="card"><div class="label">Project</div><div class="value">{_escape_html(project)}</div></div>
  <div class="card"><div class="label">Test selection</div><div class="value">{_escape_html(selection or "—")}</div></div>
  <div class="card"><div class="label">DUT host</div><div class="value">{_escape_html(host or "—")}</div></div>
  <div class="card"><div class="label">Run log</div><div class="value">{_escape_html(log_name or "—")}</div></div>
</div>
<div class="metrics">
  <div class="metric"><strong>{counts["PASS"]}</strong><span>PASS</span></div>
  <div class="metric"><strong>{counts["FAIL"]}</strong><span>FAIL</span></div>
  <div class="metric"><strong>{counts["BLOCKED"]}</strong><span>BLOCKED</span></div>
</div>
<section>
  <h2>DUT board profile</h2>
  {profile_table_html}
</section>
{usb_inventory_html}
{hdmi_summary_html}
{network_summary_html}
{pm_summary_html}
<section>
  <h2>Test execution</h2>
  {tests_html}
</section>
<footer>Generated {_escape_html(generated)} · EmbITE MVP</footer>
</div>
</body>
</html>"""


def write_html_report_file(
    run_report: dict[str, Any],
    log_path: Path,
) -> Path:
    """
    Write ``&lt;run_log_basename&gt;.html`` next to the run log.

    Returns:
        Path to the HTML file.
    """

    html_path = Path(log_path).with_suffix(".html")

    if "generated_at" not in run_report:
        run_report = dict(run_report)
        run_report["generated_at"] = datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"
        )

    run_report = dict(run_report)
    run_report["log_filename"] = Path(log_path).name

    html_path.write_text(
        build_html_report_document(run_report),
        encoding="utf-8",
    )

    return html_path


def build_report_bodies(run_report: dict[str, Any]) -> tuple[str, str]:
    """
    Return (plain_text, html) organized run summary.
    """

    project = run_report.get("project_name", "unknown")
    status = run_report.get("overall_status", "UNKNOWN")
    selection = run_report.get(
        "tests_selection_label",
        "",
    )
    host = run_report.get("connection_host", "")
    profile = run_report.get(
        "board_profile_text",
        "",
    )
    test_runs = run_report.get("test_runs", [])
    counts = _status_counts(test_runs)

    text_lines = [
        "EmbITE validation run report",
        "==============================",
        f"Project      : {project}",
        f"Overall      : {status}",
        f"Test selection: {selection}",
        f"DUT host     : {host}",
        "",
        "Results summary",
        f"  PASS    : {counts['PASS']}",
        f"  FAIL    : {counts['FAIL']}",
        f"  BLOCKED : {counts['BLOCKED']}",
        "",
        "DUT board profile",
        "-----------------",
    ]

    if profile:
        text_lines.extend(profile.splitlines())
    else:
        text_lines.append("  (not collected)")

    text_lines.append("")
    text_lines.append("Test execution details")
    text_lines.append("----------------------")

    for test_run in test_runs:
        text_lines.append("")
        text_lines.append(f"Test file: {test_run.get('file', '')}")

        for result in test_run.get("results", []):
            action = result.get(
                "raw",
                result.get("action", ""),
            )
            result_status = result.get(
                "status",
                "",
            )

            if result_status == "PASS":
                detail = result.get("result", "")
            else:
                detail = result.get("error", "")

            text_lines.append(
                f"  [{result_status}] {action}"
            )

            if detail:
                for line in str(detail).splitlines():
                    text_lines.append(f"      {line}")

    plain = "\n".join(text_lines)

    report_copy = dict(run_report)
    report_copy.setdefault(
        "generated_at",
        datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    )

    html = build_html_report_document(report_copy)

    return plain, html


def send_run_report_email(
    email_config: dict,
    run_report: dict[str, Any],
    log_path: Path | None = None,
    html_report_path: Path | None = None,
) -> str:
    """
    Send organized run report email.

    Returns:
        Short status message for console.
    """

    if not email_config.get("enabled"):
        return "Email reporting disabled."

    smtp_host = email_config.get("smtp_host", "").strip()
    if not smtp_host:
        raise ValueError(
            "email.smtp_host is required when email.enabled is true."
        )

    from_addr = email_config.get("from", "").strip()
    if not from_addr:
        raise ValueError(
            "email.from is required when email.enabled is true."
        )

    to_addrs = _normalize_addresses(
        email_config.get("to")
    )
    if not to_addrs:
        raise ValueError(
            "email.to must list at least one recipient."
        )

    cc_addrs = _normalize_addresses(
        email_config.get("cc")
    )

    smtp_port = int(
        email_config.get("smtp_port", 587)
    )
    use_tls = bool(
        email_config.get("use_tls", True)
    )
    use_ssl = bool(
        email_config.get("use_ssl", False)
    )

    username = (
        email_config.get("username", "").strip()
        or from_addr
    )

    password = os.environ.get(
        "EMBITE_SMTP_PASSWORD",
        "",
    )

    if not password:
        raise ValueError(
            "EMBITE_SMTP_PASSWORD environment variable "
            "is not set."
        )

    project = run_report.get(
        "project_name",
        "embite",
    )
    status = run_report.get(
        "overall_status",
        "UNKNOWN",
    )

    subject_template = email_config.get(
        "subject",
        "EmbITE run {project} - {status}",
    )

    subject = subject_template.format(
        project=project,
        status=status,
    )

    plain, html = build_report_bodies(run_report)

    message = EmailMessage()
    message["From"] = from_addr
    message["To"] = ", ".join(to_addrs)
    if cc_addrs:
        message["Cc"] = ", ".join(cc_addrs)
    message["Subject"] = subject
    message.set_content(plain)
    message.add_alternative(html, subtype="html")

    attach_html = bool(
        email_config.get(
            "attach_html",
            True,
        )
    )

    if (
        attach_html
        and html_report_path
        and Path(html_report_path).is_file()
    ):

        html_data = Path(html_report_path).read_bytes()

        message.add_attachment(
            html_data,
            maintype="text",
            subtype="html",
            filename=Path(html_report_path).name,
        )

    attach_log = bool(
        email_config.get(
            "attach_log",
            False,
        )
    )

    if (
        attach_log
        and log_path
        and Path(log_path).is_file()
    ):

        log_data = Path(log_path).read_bytes()
        mime_type, _encoding = mimetypes.guess_type(
            str(log_path)
        )

        if not mime_type:
            mime_type = "text/plain"

        maintype, subtype = mime_type.split(
            "/",
            1,
        )

        message.add_attachment(
            log_data,
            maintype=maintype,
            subtype=subtype,
            filename=Path(log_path).name,
        )

    recipients = to_addrs + cc_addrs

    if use_ssl:
        context = ssl.create_default_context()
        with smtplib.SMTP_SSL(
            smtp_host,
            smtp_port,
            context=context,
        ) as client:
            client.login(username, password)
            client.send_message(
                message,
                to_addrs=recipients,
            )
    else:
        with smtplib.SMTP(
            smtp_host,
            smtp_port,
        ) as client:
            client.ehlo()
            if use_tls:
                context = ssl.create_default_context()
                client.starttls(context=context)
                client.ehlo()

            client.login(username, password)
            client.send_message(
                message,
                to_addrs=recipients,
            )

    return (
        "Email report sent to "
        + ", ".join(recipients)
    )