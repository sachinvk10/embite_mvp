# EmbITE MVP — Python CLI User Guide

End-to-end guide for running EmbITE from the command line: environment setup, project configuration, test selection, execution, and report generation.

---

## Table of contents

1. [What EmbITE does](#1-what-embite-does)
2. [Prerequisites](#2-prerequisites)
3. [Python environment setup](#3-python-environment-setup)
4. [Repository layout](#4-repository-layout)
5. [Create or use a project](#5-create-or-use-a-project)
6. [Configure `project.yaml`](#6-configure-projectyaml)
7. [Write `.tst` test files](#7-write-tst-test-files)
8. [Environment variables](#8-environment-variables)
9. [Run EmbITE (CLI)](#9-run-embite-cli)
10. [Test suites and `--suite`](#10-test-suites-and---suite)
11. [Execution results (PASS / FAIL / BLOCKED)](#11-execution-results-pass--fail--blocked)
12. [Logs and HTML reports](#12-logs-and-html-reports)
13. [Email reports (optional)](#13-email-reports-optional)
14. [WSL2 and Windows report access](#14-wsl2-and-windows-report-access)
15. [Example workflows](#15-example-workflows)
16. [Domain-specific manuals](#16-domain-specific-manuals)
17. [Troubleshooting](#17-troubleshooting)

---

## 1. What EmbITE does

EmbITE (Embedded Integrated Test Environment) is a validation framework for embedded Linux DUTs (devices under test). You describe **what** to validate in simple DSL lines inside `.tst` files; EmbITE handles **how** to run checks over SSH.

Typical flow:

```text
project.yaml  →  select .tst files  →  parse DSL  →  execute on DUT  →  log + HTML report
```

The only supported entry point is the Python module:

```bash
python -m src.embite <project_path> [--suite NAMES]
```

Do **not** use `python -m src.embite.py` (the `-m` flag expects a module name without `.py`).

---

## 2. Prerequisites

| Requirement | Notes |
|-------------|--------|
| **Host** | Linux, WSL2 Ubuntu, macOS, or Windows with Python 3 |
| **DUT** | Linux with SSH enabled (MVP targets: Raspberry Pi 5, RK3588-style boards) |
| **Network** | Host can reach DUT IP on SSH port (default 22) |
| **Credentials** | DUT username in YAML; password via prompt or `EMBITE_DUT_PASSWORD` |

Run EmbITE from the **repository root** (the directory that contains `src/` and `projects/`).

---

## 3. Python environment setup

From the repository root:

```bash
cd ~/workdir/embite_mvp

# Create a virtual environment (once)
python3 -m venv .venv

# Activate (every new shell)
source .venv/bin/activate    # Linux / WSL / macOS
# .venv\Scripts\activate   # Windows CMD/PowerShell

# Install dependencies
pip install -r manual/requirements.txt
```

Dependencies:

| Package | Purpose |
|---------|---------|
| `paramiko` | SSH to the DUT |
| `pyyaml` | Load `project.yaml` |
| `pyserial` | Optional host serial adapter check (`EMBITE_HOST_SERIAL_PORT`) |
| `pytest` | Development / tests |

Verify:

```bash
which python
# e.g. .../embite_mvp/.venv/bin/python
```

---

## 4. Repository layout

```text
embite_mvp/
├── src/
│   └── embite.py              # CLI entry (orchestration)
├── board_actions/             # SSH connection, shell detection
├── lib/                       # USB, storage, HDMI, PM, network, serial
├── utility/                   # parser, executor, logging, HTML/email
├── manual/                    # Documentation (this guide)
└── projects/
    ├── raspberry_pi5/         # Sample Pi 5 project
    │   ├── config/
    │   │   └── project.yaml
    │   ├── tests/
    │   │   └── *.tst
    │   └── report/            # Created at run time (mostly gitignored)
    └── rk3588/
        └── ...
```

Each **project** is self-contained:

| Path | Role |
|------|------|
| `config/project.yaml` | DUT connection, tests, suites, reporting, policies |
| `tests/*.tst` | DSL actions (one action per line) |
| `report/runs/` | Timestamped `.log` and `.html` per run (gitignored) |
| `report/embite_latest.html` | Copy of latest HTML (gitignored; easy to open) |
| `report/export/` | Suite-named and archived HTML copies |

EmbITE creates `report/` directories automatically when reporting is enabled. You do not need to create `report/runs/` by hand.

---

## 5. Create or use a project

### Use an existing project

```bash
python -m src.embite projects/raspberry_pi5
python -m src.embite projects/rk3588
```

### Create a new project

```bash
mkdir -p projects/my_board/config projects/my_board/tests
```

Add `projects/my_board/config/project.yaml` and at least one file under `projects/my_board/tests/`, then run:

```bash
python -m src.embite projects/my_board
```

Only `.tst` files listed under `tests:` (default run) or under a named `suites:` entry (`--suite`) are executed. Files sitting in `tests/` but not listed in YAML are **not** run.

---

## 6. Configure `project.yaml`

Path: `projects/<name>/config/project.yaml`

### 6.1 Minimal example

```yaml
project:
  name: my_board
  description: EmbITE validation for my board

dut:
  name: my_dut
  platform: my_platform

  connection:
    type: ssh
    host: 192.168.1.100
    port: 22
    username: pi
    password_prompt: true

tests:
  - tests/system.tst

reporting:
  enabled: true
  directory: report/runs
  console: true

storage:
  safety:
    allow_overwrite: false
```

### 6.2 `project`

| Key | Description |
|-----|-------------|
| `name` | Used in logs, report titles, and filenames |
| `description` | Free text (informational) |

### 6.3 `dut` and `connection`

| Key | Description |
|-----|-------------|
| `dut.name` | Logical DUT label |
| `dut.platform` | Platform id (informational) |
| `connection.type` | `ssh` (MVP) |
| `connection.host` | DUT IP or hostname |
| `connection.port` | SSH port (default 22) |
| `connection.username` | SSH user |
| `connection.password_prompt` | If `true`, password is read at runtime (not stored in YAML) |

**Security:** Never put the DUT password or SMTP password in `project.yaml`. Use environment variables or an interactive prompt.

### 6.4 `tests` (default run list)

Ordered list of paths **relative to the project directory**:

```yaml
tests:
  - tests/system.tst
  - tests/USB.tst
```

Used when you run EmbITE **without** `--suite`.

### 6.5 `suites` (named groups for `--suite`)

```yaml
suites:
  os:
    - tests/system.tst
  usb:
    - tests/USB.tst
  validation:
    - tests/system.tst
    - tests/USB_inventory.tst
    - tests/HDMI_connected.tst
  all:
    - tests/system.tst
    - tests/USB.tst
    - tests/HDMI.tst
```

See [Test suites and `--suite`](#10-test-suites-and---suite).

### 6.6 `reporting`

| Key | Default | Description |
|-----|---------|-------------|
| `enabled` | — | `true` to write run logs under `directory` |
| `directory` | `report/runs` | Relative to project root |
| `console` | `true` | Mirror log lines on stdout |

### 6.7 `email` (optional)

See [Email reports](#13-email-reports-optional) and `manual/Email_report.md`.

### 6.8 `storage` / safety policy

Destructive USB storage DSL (`PARTITION_CREATE`, `FILESYSTEM_CREATE`, etc.) respects:

```yaml
storage:
  safety:
    allow_overwrite: false   # safe default
```

| `allow_overwrite` | Behavior |
|-------------------|----------|
| `false` | Existing partitions/data on selected USB devices → **BLOCKED**; dependent steps stop |
| `true` | May repartition/format only devices tied to prior `USB_SELECT` ports |

Dynamic values (`/dev/sda`, mount points, partition sizes) are **not** in YAML; they come from DSL (`USB_DETECT`, `USB_SELECT`, `PARTITION_CREATE gpt 1 2G`, …).

### 6.9 `hdmi` (optional)

```yaml
hdmi:
  backend: auto          # DRM sysfs first, then VideoCore tvservice on Pi
  expected_ports: 2      # informational on Pi 5
  strict_port_count: false
```

Overrides: `EMBITE_HDMI_EXPECTED_PORTS`, `EMBITE_HDMI_STRICT_PORTS` (see [Environment variables](#8-environment-variables)).

Details: `manual/HDMI_DSL.md`.

### 6.10 `network` (optional)

```yaml
network:
  expected_ethernet: eth0
  ping_hosts: []         # empty = use default gateway for NET_PING
  ping_count: 2
  ping_timeout_sec: 3
```

Details: `manual/NET_networking.md`.

### 6.11 `pm` (optional)

Power-management read-only checks. Empty `{}` is valid.

Details: `manual/PM_power_management.md`.

### 6.12 `serial` (optional)

DUT UART discovery runs over SSH. Optional host COM port:

```yaml
serial:
  host_port: COM3   # or set EMBITE_HOST_SERIAL_PORT
```

On WSL, Windows `COM3` is often invisible; use Windows Python or set the variable only when the port exists on the runner.

---

## 7. Write `.tst` test files

- One **DSL action** per line (comments start with `#`).
- Actions can take arguments on the same line (e.g. `USB_SELECT 1 2`, `HDMI_SELECT 1`).
- Blank lines are ignored.
- Any supported action can appear in any `.tst` file; the filename is only organizational.

### 7.1 System (always available via ActionRegistry)

| Action | Purpose |
|--------|---------|
| `GET_HOSTNAME` | DUT hostname |
| `GET_IP_ADDRESS` | IP addresses |
| `GET_OS` | OS identification |
| `GET_KERNEL` | Kernel version |
| `GET_ARCHITECTURE` | CPU architecture |
| `GET_MEMORY` | Memory summary |

Example `tests/system.tst`:

```text
GET_HOSTNAME
GET_IP_ADDRESS
GET_OS
GET_KERNEL
GET_ARCHITECTURE
GET_MEMORY
```

### 7.2 USB and storage

| Action | Purpose |
|--------|---------|
| `USB_LIST` | List external USB devices |
| `USB_PERIPHERALS` | Inventory grouped by role |
| `USB_DETECT` | Topology / hardware ports → RuntimeContext |
| `USB_SELECT` | Select ports for storage workflow |
| `STORAGE_INSPECT` | Inspect selected storage |
| `STORAGE_CHECK_MOUNT` | Mount state |
| `STORAGE_UNMOUNT` | Unmount selected partitions |
| `STORAGE_MOUNT` | Mount under EmbITE paths |
| `PARTITION_LIST` | Partitions on selected USB storage |
| `PARTITION_CREATE` | e.g. `PARTITION_CREATE gpt 1 2G` |
| `FILESYSTEM_DETECT` | Detect FS on partitions |
| `FILESYSTEM_CREATE` | e.g. `FILESYSTEM_CREATE ext4` |

USB inventory: `manual/USB_peripherals.md`.

### 7.3 HDMI

| Action | Purpose |
|--------|---------|
| `HDMI_LIST` / `HDMI_DETECT` / `HDMI_SELECT` | Port discovery and selection |
| `HDMI_STATUS` / `HDMI_EDID` / `HDMI_MODES` | Connection and display metadata |
| `HDMI_CURRENT_MODE` / `HDMI_SET_MODE` | Mode read/set |
| `HDMI_AUDIO` / `HDMI_SIGNAL` | Audio and link summary |
| `HDMI_EDID_DUMP` / `HDMI_TIMING` / `HDMI_BANDWIDTH` | Extended validation |
| `HDMI_LINK_INFO` / `HDMI_AUDIO_DETAIL` | Link and audio detail |

Full reference: `manual/HDMI_DSL.md`.

### 7.4 Power management (PM)

`PM_LIST`, `PM_DETECT`, `PM_CPU_INFO`, `PM_CPU_IDLE`, `PM_THERMAL`, `PM_THROTTLE`, `PM_POWER_SUPPLY`, `PM_SUSPEND_INFO`.

### 7.5 Network

`NET_CAPABILITIES`, `NET_LIST`, `NET_DETECT`, `NET_SELECT`, `NET_STATUS`, `NET_ADDRESSES`, `NET_ETHTOOL`, `NET_STATS`, `NET_ROUTES`, `NET_GATEWAY`, `NET_DNS`, `NET_PING`.

### 7.6 Serial (read-only)

`SERIAL_CAPABILITIES`, `SERIAL_LIST`, `SERIAL_DETECT`, `SERIAL_SELECT`, `SERIAL_STATUS`.

Example:

```text
SERIAL_CAPABILITIES
SERIAL_LIST
SERIAL_DETECT
SERIAL_SELECT 1
SERIAL_STATUS
```

---

## 8. Environment variables

| Variable | When to set | Effect |
|----------|-------------|--------|
| `EMBITE_DUT_PASSWORD` | Non-interactive / CI | DUT SSH password (instead of prompt) |
| `EMBITE_DUT_HOST` | Bench with changing IP | Overrides `dut.connection.host` |
| `EMBITE_DUT_USERNAME` | Different SSH user | Overrides `dut.connection.username` |
| `EMBITE_HDMI_EXPECTED_PORTS` | Pi 2 vs Pi 5 benches | Integer port count, or `skip`/`any`/`off` to disable strict expectations |
| `EMBITE_HDMI_STRICT_PORTS` | Policy | `0`/`1` or `true`/`false` for `strict_port_count` |
| `EMBITE_HOST_SERIAL_PORT` | USB-UART on Windows host | e.g. `COM3` for optional host adapter check |
| `EMBITE_SMTP_PASSWORD` | Email enabled | SMTP login password |
| `EMBITE_OPEN_HTML_REPORT` | Default opens browser | Set `0` to disable auto-open |
| `EMBITE_REPORT_HTTP` | Default serves HTTP | Set `0` to disable local server |
| `EMBITE_REPORT_HTTP_PORT` | HTTP server | Default `8765` |
| `EMBITE_WINDOWS_USER` | WSL | Windows profile name under `C:\Users\...` for report copy |

Example non-interactive run:

```bash
export EMBITE_DUT_PASSWORD='your-dut-password'
export EMBITE_DUT_HOST=192.168.29.234

python -m src.embite projects/raspberry_pi5 --suite validation
```

---

## 9. Run EmbITE (CLI)

### Syntax

```bash
python -m src.embite <project_path> [--suite NAMES]
```

| Argument | Description |
|----------|-------------|
| `project_path` | Directory containing `config/project.yaml` (e.g. `projects/raspberry_pi5`) |
| `--suite`, `-s` | Comma-separated suite names from `suites:` in YAML |

### Help

```bash
python -m src.embite --help
```

Invalid suite names print available suites from `project.yaml`.

### What happens at startup

1. Load `config/project.yaml`
2. Resolve test file list (`tests` or `--suite`)
3. Start `RunLogger` (if `reporting.enabled`)
4. Prompt for DUT password (unless `EMBITE_DUT_PASSWORD` is set)
5. SSH connect, detect OS/shell
6. Print DUT board profile (for reports)
7. For each `.tst` file: parse lines → execute registered DSL handlers
8. Disconnect, finalize overall status
9. Write HTML report, optional email, optional browser/HTTP open

---

## 10. Test suites and `--suite`

| Mode | Command | Files used |
|------|---------|------------|
| Default | `python -m src.embite projects/raspberry_pi5` | `tests:` only |
| One suite | `--suite hdmi` | `suites.hdmi` |
| Multiple | `--suite os,hdmi` | Merged order; duplicates run once |
| Full project set | `--suite all` | Whatever you defined under `suites.all` |

**Important:** `--suite` **replaces** the default `tests:` list for that run; it does not append.

Raspberry Pi 5 ships a read-only bench suite:

```bash
python -m src.embite projects/raspberry_pi5 --suite validation
```

Includes: system, USB inventory, HDMI connected checks, PM read-only, network read-only, serial read-only.

More examples: `manual/Test_suites.md`.

---

## 11. Execution results (PASS / FAIL / BLOCKED)

| Status | Meaning |
|--------|---------|
| **PASS** | All executed DSL actions succeeded |
| **FAIL** | At least one action failed (assertion, SSH error, missing tool on DUT, etc.) |
| **BLOCKED** | Safety rule stopped destructive storage work (e.g. data present with `allow_overwrite: false`) |

The run log ends with `Overall status:` and `Final status:`.

Per-action lines show **PASS**, **FAIL**, or **BLOCKED** with result text.

---

## 12. Logs and HTML reports

### 12.1 Text run log

When `reporting.enabled: true`:

```text
projects/<project>/report/runs/<project_name>_<timestamp>.log
```

The log includes test selection, each action, DUT profile, and paths. Console output mirrors the log when `reporting.console: true`.

### 12.2 Per-run HTML

Written next to the log:

```text
projects/<project>/report/runs/<same_basename>.html
```

Content includes:

- Overall PASS/FAIL/BLOCKED banner and action counts
- DUT host and board profile
- Grouped sections (USB inventory, HDMI, network, PM where applicable)
- Per–test-file tables of every DSL action and result
- Path to the text log

### 12.3 Download-friendly copies

After each run, the same HTML is copied to:

| Location | Purpose |
|----------|---------|
| `report/embite_latest.html` | Latest run for any suite (primary “open me” file) |
| `report/export/<suite>_latest.html` | Latest for that suite name |
| `report/export/<suite>_<host>_latest.html` | Per-suite, per-DUT IP |
| `report/export/embite_report_<timestamp>.html` | Archived snapshot |

See also `projects/raspberry_pi5/report/export/README.txt`.

Console prints resolved paths, for example:

```text
HTML per-run file (gitignored): .../report/runs/raspberry_pi5_....html
HTML report (Windows — double-click): C:\Users\...\EmbITE_latest_report.html
HTML report (WSL path): .../report/embite_latest.html
HTML in browser (paste if needed): http://localhost:8765/index.html
```

Generated HTML under `report/runs/`, `embite_latest.html`, `index.html`, and `export/*.html` are gitignored; do not commit them.

### 12.4 Disable auto-open / HTTP

```bash
export EMBITE_OPEN_HTML_REPORT=0
export EMBITE_REPORT_HTTP=0
python -m src.embite projects/raspberry_pi5
```

Manual open (Linux/WSL):

```bash
xdg-open projects/raspberry_pi5/report/embite_latest.html
```

---

## 13. Email reports (optional)

Enable in `project.yaml`:

```yaml
email:
  enabled: true
  smtp_host: smtp.gmail.com
  smtp_port: 587
  use_tls: true
  from: your-sender@gmail.com
  to:
    - team@example.com
  subject: "EmbITE run {project} - {status}"
  attach_html: true
  attach_log: false
```

Before running:

```bash
export EMBITE_SMTP_PASSWORD='app-password-or-smtp-secret'
```

Full field reference: `manual/Email_report.md`.

---

## 14. WSL2 and Windows report access

When EmbITE runs under WSL:

1. HTML is copied to `C:\Users\<user>\EmbITE_latest_report.html` and often the Desktop.
2. `EmbITE_open_report.bat` is written in the same profile folder.
3. Default browser open uses `powershell.exe Start-Process` (not fragile UNC `cmd start`).
4. Optional `python -m http.server` serves `report/index.html` (copy of latest) on port **8765** by default.

Set Windows username if auto-detection picks the wrong profile:

```bash
export EMBITE_WINDOWS_USER=sachi
```

---

## 15. Example workflows

### 15.1 Quick OS smoke test

```bash
cd ~/workdir/embite_mvp
source .venv/bin/activate

python -m src.embite projects/raspberry_pi5 --suite os
```

### 15.2 Full read-only validation (Pi 5)

```bash
EMBITE_DUT_PASSWORD=welcome \
  python -m src.embite projects/raspberry_pi5 --suite validation
```

Optional host serial adapter on Windows:

```bash
EMBITE_DUT_PASSWORD=welcome EMBITE_HOST_SERIAL_PORT=COM3 \
  python -m src.embite projects/raspberry_pi5 --suite validation
```

### 15.3 HDMI only

```bash
python -m src.embite projects/raspberry_pi5 --suite hdmi_connected
```

### 15.4 USB storage (destructive — test media only)

1. Set `storage.safety.allow_overwrite: true` in YAML **only** for disposable drives.
2. Use a `.tst` with `USB_DETECT`, `USB_SELECT`, partition/filesystem actions.
3. Run default `tests` or a custom suite.

### 15.5 New board from template

1. Copy `projects/raspberry_pi5` to `projects/my_board` (or create minimal tree).
2. Edit `config/project.yaml`: `host`, `username`, `tests` / `suites`.
3. Adjust or add `.tst` files.
4. `python -m src.embite projects/my_board`

---

## 16. Domain-specific manuals

| Topic | File |
|-------|------|
| Test suites CLI | `manual/Test_suites.md` |
| HDMI DSL | `manual/HDMI_DSL.md` |
| USB peripherals | `manual/USB_peripherals.md` |
| Networking | `manual/NET_networking.md` |
| Power management | `manual/PM_power_management.md` |
| Email | `manual/Email_report.md` |
| Step-by-step MVP walkthrough | `manual/Execution steps.md` |

---

## 17. Troubleshooting

| Symptom | Things to check |
|---------|-----------------|
| `No tests configured` | Add `tests:` or run with `--suite <name>` |
| `Unknown suite` | Run lists suites on stderr; fix spelling in `--suite` |
| SSH connection fails | Ping DUT, verify `host`/`port`/`username`, firewall, `EMBITE_DUT_PASSWORD` |
| Password prompt in CI | Set `EMBITE_DUT_PASSWORD` |
| HDMI actions fail on DUT | `backend: auto`; install `libdrm-tests` / `modetest` on DUT if using DRM set-mode |
| Storage **BLOCKED** | Expected with `allow_overwrite: false` and existing data; use test stick or policy change |
| COM port / serial host check skipped on WSL | Normal — set `EMBITE_HOST_SERIAL_PORT` only on Windows-native Python |
| Browser does not open | Open `report/embite_latest.html` manually or use printed `http://localhost:8765/index.html` |
| HTML “missing” in IDE | Use `report/embite_latest.html`, not gitignored `report/runs/` paths |

---

## Pytest (same DSL engine)

EmbITE core execution is in `src/embite_engine.py` (shared with CLI).

| Command | Purpose |
|---------|---------|
| `pytest tests/unit` | No DUT — suite resolution, transport rules |
| `EMBITE_RUN_HARDWARE=1 EMBITE_DUT_PASSWORD=*** EMBITE_SUITE=os pytest tests/integration -m hardware -v` | One pytest test per `.tst` file |

Environment: `EMBITE_PROJECT` (default `projects/raspberry_pi5`), `EMBITE_SUITE` (default `os`).

`.tst` files are unchanged; pytest asserts on the same PASS/FAIL/BLOCKED results as the CLI.

---

## Quick reference card

```bash
# Setup
cd ~/workdir/embite_mvp && source .venv/bin/activate
pip install -r manual/requirements.txt

# Run default tests from project.yaml
python -m src.embite projects/raspberry_pi5

# Run named suite(s)
python -m src.embite projects/raspberry_pi5 -s validation
python -m src.embite projects/raspberry_pi5 -s os,hdmi

# Non-interactive
EMBITE_DUT_PASSWORD=*** python -m src.embite projects/raspberry_pi5 -s validation

# Open latest report
xdg-open projects/raspberry_pi5/report/embite_latest.html
```