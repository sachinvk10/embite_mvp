# EmbITE MVP — System architecture

This document describes the **current** EmbITE MVP architecture: shared execution engine, dual entry points (CLI and pytest), DSL test layout, and planned stage/shell behavior.

Related detail:

- [Stage & shell (U-Boot vs Linux)](EmbITE_Stage_and_Shell_Architecture.md)
- [CLI user guide](CLI_User_Guide.md)
- [Test suites](Test_suites.md)

---

## 1. Architectural principles

| Principle | Meaning |
|-----------|---------|
| **DSL as source of truth** | Scenarios live in `.tst` files; not duplicated in Python test code. |
| **One execution engine** | Parse → execute → PASS/FAIL/BLOCKED is shared by CLI and pytest. |
| **Two entry points** | CLI for operators/reports; pytest for CI and per-file gates. |
| **Stage-aware transport** | Linux tests use SSH; U-Boot tests require **serial** (mandatory pre-check). |
| **Project isolation** | Each board/bench has `projects/<name>/` with its own YAML and test folders. |

---

## 2. High-level system diagram

```mermaid
flowchart TB
    subgraph Operators_and_CI
        CLI["python -m src.embite"]
        PY["pytest tests/"]
    end

    subgraph Entry_modules
        EMB["src/embite.py\nfinalize HTML / email"]
        ENG["src/embite_engine.py"]
    end

    subgraph Core_framework
        SEL["utility/test_selection\nresolve_test_files"]
        PAR["utility/parser\nTestParser"]
        EX["utility/executor\nTestExecutor"]
        REG["utility/action_registry"]
        CTX["utility/runtime_context"]
        LOG["utility/logger\nRunLogger"]
        RPT["utility/report_html\nutility/email_report"]
    end

    subgraph Domain_libs
        LIB["lib/usb · storage · hdmi\nlib/network · pm · serial"]
    end

    subgraph DUT_access
        BA["board_actions/BoardActions\nSSH today"]
    end

    subgraph Project_assets
        YAML["config/project.yaml"]
        TL["tests_linux/*.tst"]
        TU["tests_uboot/*.tst"]
    end

    subgraph DUT
        LINUX["Linux on DUT"]
    end

    CLI --> EMB --> ENG
    PY --> ENG
    YAML --> SEL
    TL --> PAR
    TU --> PAR
    SEL --> ENG
    ENG --> BA
    ENG --> PAR --> EX --> REG --> LIB --> BA
    ENG --> CTX
    ENG --> LOG
    EMB --> RPT
    BA --> LINUX
```

---

## 3. Dual entry points (same engine, different drivers)

```mermaid
flowchart LR
    subgraph Different
        A["CLI driver\nrun_embite_project()\nall .tst in suite\none overall status"]
        B["Pytest driver\nsession fixture\nrun_tst_file() per .tst\nassert per file"]
    end

    subgraph Same
        C["embite_engine\nconnect · parse · execute"]
        D[".tst DSL"]
    end

    A --> C
    B --> C
    D --> C
```

| Aspect | CLI (`src/embite.py`) | Pytest (`tests/`) |
|--------|------------------------|-------------------|
| **Invoke** | `python -m src.embite <project> [--suite]` | `pytest tests/integration -m hardware` |
| **Orchestration** | Single run over full suite | One test item per `.tst` (parametrized) |
| **Password** | Prompt or `EMBITE_DUT_PASSWORD` | `EMBITE_DUT_PASSWORD` (non-interactive) |
| **Primary report** | Log + **HTML** + optional email | **PASS/FAIL** + JUnit XML |
| **Overall verdict** | One `overall_status` | Per-file; aggregate in CI if needed |
| **No DUT** | Fails at SSH connect | `tests/unit` without DUT; integration skipped or ERROR |

---

## 4. DSL execution pipeline (shared)

```mermaid
sequenceDiagram
    participant T as tests_linux/foo.tst
    participant P as TestParser
    participant X as TestExecutor
    participant R as ActionRegistry
    participant L as lib/* API
    participant B as BoardActions
    participant D as DUT

  Note over T,D: Same sequence for CLI and pytest

    T->>P: parse lines
    P->>X: list of actions + args
    loop Each DSL line
        X->>R: resolve action name
        R->>L: call handler
        L->>B: send_command / scripts
        B->>D: SSH
        D-->>B: stdout/stderr
        B-->>L: result
        L-->>X: PASS / FAIL / BLOCKED
    end
```

**RuntimeContext** carries state across actions in one run (e.g. `USB_DETECT` → `USB_SELECT` → storage ops).

---

## 5. Repository layout

```text
embite_mvp/
├── src/
│   ├── embite.py              # CLI entry + HTML/email
│   └── embite_engine.py       # Shared runtime (CLI + pytest)
├── board_actions/             # SSH session
├── lib/                       # DSL implementations
├── utility/                   # parser, executor, registry, selection, logs
├── tests/                     # Host pytest (not DUT DSL)
│   ├── unit/
│   └── integration/
├── projects/<board>/
│   ├── config/project.yaml
│   ├── tests_linux/           # Linux stage DSL
│   ├── tests_uboot/           # Bootloader stage DSL (serial)
│   └── report/
├── pytest.ini
└── manual/
    └── architecture.md        # this file
```

---

## 6. Project configuration and test folders

```mermaid
flowchart TB
    subgraph project_yaml
        CONN["dut.connection\n type: ssh"]
        BOOT["dut.boot_connection\n type: serial"]
        SUITES["suites:\n validation → tests_linux/..."]
    end

    subgraph folders
        L["tests_linux/\nGET_* USB_* HDMI_* NET_* ..."]
        U["tests_uboot/\nUBOOT_* future"]
    end

    CONN --> L
    BOOT --> U
    SUITES --> L
    SUITES --> U
```

| Folder | Stage | Transport | Example suite |
|--------|--------|-----------|----------------|
| `tests_linux/` | Linux | SSH (`dut.connection`) | `validation`, `usb_inventory` |
| `tests_uboot/` | U-Boot | Serial (`dut.boot_connection`) | `uboot_smoke` |

---

## 7. Transport pre-check (U-Boot vs SSH)

Before connect, the engine validates that **U-Boot tests are not requested with SSH only**.

```mermaid
flowchart TD
    START([Resolve suite → file list]) --> UB{Any path under\ntests_uboot/?}
    UB -->|No| SSHOK[Allow SSH for Linux tests]
    UB -->|Yes| SER{boot_connection\nserial + port?}
    SER -->|Yes| RUN[Proceed connect]
    SER -->|No| ERR["TransportPolicyError\nSelect serial for U-Boot\nRetrigger run"]
    ERR --> EXIT([Exit 2 — no DSL run])
```

Implementation: `validate_transport_policy()` in `src/embite_engine.py`.

---

## 8. StageManager (target — partial in MVP)

Linux-only SSH is implemented today. **Stage detection** (U-Boot prompt vs Linux shell), boot transitions, and stage-filtered suites are specified in [EmbITE_Stage_and_Shell_Architecture.md](EmbITE_Stage_and_Shell_Architecture.md).

```mermaid
flowchart TB
    subgraph future_StageManager
        DET[detect stage]
        TR[transition\nenter_linux / enter_uboot]
        FIL[filter tests by stage]
    end

    subgraph transports_future
        SSH[SshLinuxSession]
        SER[SerialInteractiveSession]
    end

    DET --> TR --> FIL
    FIL --> SSH
    FIL --> SER
```

---

## 9. Reporting architecture

```mermaid
flowchart LR
    subgraph Engine
        RR[run_report dict\ntest_runs + statuses]
    end

    subgraph CLI_only
        LOG[report/runs/*.log]
        HTML[embite_latest.html\nreport/export/]
        EM[optional email]
    end

    subgraph Pytest
        JU[JUnit XML]
        VR[verbose PASS/FAIL per .tst]
    end

    RR --> LOG
    RR --> HTML
    RR --> EM
    RR -.->|optional hook| JU
```

---

## 10. Key modules (reference)

| Module | Responsibility |
|--------|----------------|
| `src/embite_engine.py` | `load_project_context`, `connect_runtime`, `EmbiteRuntime.run_tst_file`, `run_embite_project` |
| `src/embite.py` | CLI args, `run_embite_project`, HTML/email/browser |
| `utility/test_selection.py` | `tests:` default list and `--suite` resolution |
| `utility/parser.py` | `.tst` → action dicts |
| `utility/executor.py` | Invoke registry; halt on BLOCKED |
| `board_actions/board_actions.py` | SSH connect, `send_command`, system `GET_*` |
| `lib/*.py` | USB, storage, HDMI, NET, PM, serial DSL bodies |

---

## 11. Example: USB inventory (one suite, two views)

**DSL file** (unchanged for both): `tests_linux/USB_inventory.tst`

```text
USB_LIST
USB_PERIPHERALS
USB_DETECT
```

| | CLI | Pytest |
|---|-----|--------|
| Command | `--suite usb_inventory` | `EMBITE_SUITE=usb_inventory pytest tests/integration -m hardware` |
| Visible result | Log lines per action + **Overall PASS** + HTML USB section | `test_dsl_tst_file[tests_linux/USB_inventory.tst] PASSED` |
| Engine actions | Same three calls into `lib/usb.py` | Same |

---

## 12. Evolution roadmap (architecture)

| Wave | Add to architecture |
|------|---------------------|
| **Done** | Shared `embite_engine`, pytest bridge, `tests_linux` / `tests_uboot` split, transport pre-check |
| **Next** | `StageManager` + serial session for U-Boot |
| **Later** | PCIe/storage read-only DSL, performance stage (fio/iperf orchestration) |
| **Separate program** | Android/RK panel feasibility (ADB) — see feasibility doc |

---

## 13. Quick command map

```bash
# Operator / HTML
python -m src.embite projects/raspberry_pi5 --suite validation

# CI unit (no DUT)
pytest tests/unit -v

# CI / dev integration (DUT required)
EMBITE_RUN_HARDWARE=1 EMBITE_DUT_PASSWORD=*** EMBITE_SUITE=usb_inventory \
  pytest tests/integration -m hardware -v
```

---

*Last updated to reflect shared engine, pytest integration, and Linux/U-Boot test folder layout.*