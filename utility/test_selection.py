"""
EmbITE MVP - Test suite selection

Resolves which .tst files to run from project.yaml and optional --suite.
"""

from __future__ import annotations


def normalize_suite_names(suite_argument: str) -> list[str]:
    """
    Parse a comma-separated suite list.

    Example:
        "os,hdmi" -> ["os", "hdmi"]
    """

    if not suite_argument or not str(suite_argument).strip():
        return []

    parts = []
    for piece in str(suite_argument).split(","):
        name = piece.strip().lower()
        if name and name not in parts:
            parts.append(name)

    return parts


def resolve_test_files(
    config: dict,
    suite_argument: str | None = None,
) -> tuple[list[str], str]:
    """
    Determine ordered .tst paths relative to the project directory.

    Parameters:
        config:
            Loaded project.yaml content.

        suite_argument:
            Optional comma-separated suite names from the CLI (--suite).

    Returns:
        (test_paths, description_for_logs)

    Rules:
        - If --suite is omitted: use the top-level ``tests`` list.
        - If --suite is provided: use the ``suites`` map only.
        - Multiple suites are run in the order given; duplicate files
          are skipped while preserving first occurrence.
    """

    default_tests = config.get("tests") or []
    if not isinstance(default_tests, list):
        raise ValueError(
            "project.yaml 'tests' must be a list of .tst paths."
        )

    suites_config = config.get("suites") or {}
    if suites_config and not isinstance(suites_config, dict):
        raise ValueError(
            "project.yaml 'suites' must be a mapping of name to file lists."
        )

    if not suite_argument:
        if not default_tests:
            raise ValueError(
                "No tests configured. Add 'tests:' in project.yaml or "
                "run with --suite <name> (see 'suites:' in project.yaml)."
            )
        return list(default_tests), "default tests from project.yaml"

    suite_names = normalize_suite_names(suite_argument)
    if not suite_names:
        raise ValueError(
            "--suite was provided but no suite names were recognized."
        )

    if not suites_config:
        raise ValueError(
            "No 'suites:' section in project.yaml. Add named suites or "
            "omit --suite to use the 'tests:' list."
        )

    resolved: list[str] = []
    missing: list[str] = []

    for name in suite_names:
        entries = suites_config.get(name)
        if entries is None:
            # Allow shorthand: usb -> tests/USB.tst if suite key missing
            missing.append(name)
            continue

        if not isinstance(entries, list):
            raise ValueError(
                f"Suite '{name}' in project.yaml must be a list of paths."
            )

        for entry in entries:
            path = str(entry).strip()
            if path and path not in resolved:
                resolved.append(path)

    if missing:
        available = ", ".join(sorted(suites_config.keys()))
        raise ValueError(
            "Unknown suite(s): "
            + ", ".join(missing)
            + f". Available suites: {available}"
        )

    if not resolved:
        raise ValueError(
            f"Suite(s) {', '.join(suite_names)} did not resolve any test files."
        )

    description = (
        "suite(s): "
        + ", ".join(suite_names)
    )
    return resolved, description


def format_suite_help(suites_config: dict) -> str:
    """Human-readable suite list for CLI errors and --help."""

    if not suites_config:
        return "(no suites defined in project.yaml)"

    lines = []
    for name in sorted(suites_config.keys()):
        files = suites_config.get(name) or []
        joined = ", ".join(str(f) for f in files)
        lines.append(f"  {name}: {joined}")

    return "\n".join(lines)