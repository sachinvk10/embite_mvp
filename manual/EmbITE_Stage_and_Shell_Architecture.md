# EmbITE — Stage detection, shell identification, and intelligent test selection

**Purpose:** After connect, EmbITE must know **which runtime** it is talking to (U-Boot / EDK2 vs Linux vs unknown), run **only tests that match that stage**, and **transition** when the suite requires a different stage (e.g. Linux tests requested but prompt is U-Boot → boot into Linux, wait, then run Linux `.tst` files).

**Status:** Architecture target (not fully implemented in MVP). MVP today: SSH + per-command `exec_command`, `detect_environment()` reads `$SHELL` on **Linux only**; no U-Boot stage or suite filtering.

---

## 1. Problem statement

| Requirement | Example |
|-------------|---------|
| Detect prompt/shell | Prompt is `=>` (U-Boot) vs `pi@raspberrypi:~$` (Linux bash) |
| Flag-driven tests | Suite flagged `uboot` runs only bootloader DSL; `linux` runs only Linux DSL |
| Auto transition | Flag `linux` but session is U-Boot → issue `boot` (or defined command), wait for Linux login/shell, then run Linux tests |
| Safety | Do not run Linux `parted`/`mkfs` actions while still in U-Boot; do not run `mtest` in Linux SSH by mistake |
| Reporting | HTML report sections: **Stage: U-Boot** / **Stage: Linux** with transition log |

---

## 2. Current MVP (baseline)

```text
SSH connect (paramiko)
    → exec_command per DSL action (non-interactive)
    → detect_environment(): uname -s, $SHELL, getent passwd
    → all configured .tst run regardless of shell nuances
```

**Gaps:**

- No **interactive** prompt read (needed for U-Boot).
- `$SHELL` reflects login shell, **not** necessarily the shell used by `exec_command` (often `/bin/sh` → dash on Debian).
- HDMI/NET/PM already force **`bash <<'EOF'`** on DUT because dash breaks scripts — shell capability should be **probed**, not assumed.
- No **`stage`** on suites; no reboot/boot orchestration.

---

## 3. Target architecture (high level)

```text
                    ┌─────────────────────────────────┐
                    │  embite.py — run orchestrator   │
                    │  resolve suites + stage policy    │
                    └───────────────┬─────────────────┘
                                    │
                    ┌───────────────▼─────────────────┐
                    │  StageManager                   │
                    │  • required stages for this run   │
                    │  • detect current stage           │
                    │  • transition (boot / reboot)     │
                    │  • filter test files / actions    │
                    └───────────────┬─────────────────┘
                                    │
              ┌─────────────────────┼─────────────────────┐
              │                     │                     │
    ┌─────────▼────────┐ ┌────────▼────────┐ ┌─────────▼────────┐
    │ Transport: Linux │ │ Transport:      │ │ Transport:       │
    │ SshSession       │ │ UBootSerial or  │ │ (future JTAG)    │
    │ (exec + shell)   │ │ SshInteractive  │ │                  │
    └─────────┬────────┘ └────────┬────────┘ └─────────┬────────┘
              │                     │                     │
              └─────────────────────┼─────────────────────┘
                                    │
                    ┌───────────────▼─────────────────┐
                    │  SessionContext                 │
                    │  stage, shell, capabilities[]   │
                    └───────────────┬─────────────────┘
                                    │
                    ┌───────────────▼─────────────────┐
                    │  TestExecutor + ActionRegistry  │
                    │  skip/BLOCK if stage mismatch   │
                    └─────────────────────────────────┘
```

---

## 4. Stages and detection

### 4.1 Stage enum

| Stage ID | Typical prompt / probe | Transport |
|----------|-------------------------|-----------|
| `uboot` | `=> `, `Hush>` , `U-Boot` banner; `version` works | Serial / netconsole **interactive**; rarely SSH |
| `linux` | `uname -s` → Linux; `PS1` with `$`/`#`; `type bash` | SSH `exec_command` and/or interactive shell |
| `unknown` | Detection failed — do not run destructive tests | — |

### 4.2 Detection order (recommended)

1. **Banner drain** (interactive only): read buffer after open until idle or timeout.
2. **Regex on prompt tail:** U-Boot `=>`, EDK2 `Shell>` , Linux `#`/`$` with hostname.
3. **Probe commands** (stage-specific, non-destructive):

   | Probe | U-Boot | Linux |
   |-------|--------|-------|
   | `version` | U-Boot version string | usually fails / not found |
   | `uname -s` | fails or missing | `Linux` |
   | `help` | long U-Boot help | shell builtin / not found |

4. **Capabilities** (after stage known):

   | Capability | Linux check |
   |------------|-------------|
   | `bash` | `command -v bash` |
   | `sh_posix` | always if linux |
   | `sysfs` | `test -d /sys/class/net` |
   | `drm_hdmi` | `test -d /sys/class/drm` |

Store in **`SessionContext`** attached to the run (and board profile in HTML).

### 4.3 SSH vs serial (important)

| Mechanism | U-Boot | Linux |
|-----------|--------|-------|
| SSH `exec_command("cmd")` | **Not suitable** for U-Boot prompt parsing | **OK** for most GET_/simple cmds |
| SSH `invoke_shell()` | Possible if something forwards to UART; uncommon | OK for prompt + `sudo` flows |
| **Serial / USB-UART** | **Primary** for Phase 1 | After boot, same port may show Linux login/getty |

**Architecture rule:** `connection.type: serial` + optional `connection.type: ssh` for Linux-only post-boot; or **composite** project with `boot_console` + `runtime_console`.

---

## 5. Configuration (`project.yaml`)

### 5.1 Connection and stage policy

```yaml
dut:
  connection:
  # Linux runtime (after boot)
    type: ssh
    host: 192.168.29.234
    username: pi
    password_prompt: true

  # Bootloader console (optional)
  boot_connection:
    type: serial
    port: /dev/ttyUSB0   # host; or COM3 via EMBITE_HOST_SERIAL_PORT
    baud: 115200

  stage_policy:
    # Stages this project can use
    allowed: [uboot, linux]
    default_detect: auto   # auto | uboot | linux

  boot:
    # When run needs linux but current stage is uboot:
    enter_linux:
      commands:
        - "boot"
      # or: "run bootcmd", distro-specific
      wait_for:
        pattern: "login:"
        # or regex: "raspberrypi login:"
      timeout_sec: 180
      # Then optional: auto SSH connect if Linux only on SSH
      then_connect_ssh: true

    # When run needs uboot but current stage is linux (optional, harder):
    enter_uboot:
      command: "sudo reboot"
      interrupt_autoboot_key: " "
      interrupt_delay_ms: 200
      wait_for_prompt: "=>"
      timeout_sec: 60
```

### 5.2 Project folder layout (Linux vs U-Boot tests)

```text
projects/<board>/
├── config/project.yaml
├── tests_linux/          # Linux stage — SSH (existing DSL)
│   ├── system.tst
│   ├── NET_read_only.tst
│   └── …
└── tests_uboot/          # U-Boot stage — serial mandatory
    ├── storage_smoke.tst
    └── …
```

Convention: **physical separation** so operators see which transport each folder needs. Suite paths always use `tests_linux/...` or `tests_uboot/...`.

### 5.3 Suites and tests tagged by stage

```yaml
suites:
  uboot_smoke:
    stage: uboot
    tests:
      - tests_uboot/storage_smoke.tst

  validation:
    stage: linux
    tests:
      - tests_linux/system.tst
      - tests_linux/NET_read_only.tst

  factory:
    # Multi-stage: run in order, transitions allowed
    stages:
      - stage: uboot
        tests:
          - tests/uboot_storage_pcie.tst
      - stage: linux
        transition: enter_linux
        tests:
          - tests/system.tst
          - tests/validation_linux.tst
```

Per-file override (optional header in `.tst`):

```text
# embite: stage=linux requires=bash,sysfs
GET_HOSTNAME
```

### 5.4 CLI

```bash
# Auto-detect and run only matching tests in suite
python -m src.embite projects/rk3588 --suite validation

# Force stage filter
python -m src.embite projects/rk3588 --suite factory --stage auto

# Linux only, fail if still uboot after transition attempt
python -m src.embite projects/rk3588 --suite validation --require-stage linux
```

---

## 6. Runtime flow (state machine)

```text
START
  │
  ├─ Load suite(s) → expand to list of (stage, .tst) pairs
  │
  ├─ CONNECT primary transport (serial and/or ssh per policy)
  │
  ├─ DETECT_STAGE → SessionContext.stage
  │
  FOR each (required_stage, test_file) in plan:
  │
  ├─ IF current_stage != required_stage:
  │     ├─ IF transition defined in boot.*:
  │     │     RUN transition (e.g. enter_linux)
  │     │     RE-DETECT_STAGE
  │     ├─ ELIF --require-stage:
  │     │     FAIL or BLOCK entire run with clear message
  │     └─ ELSE SKIP test_file (log SKIP: wrong stage)
  │
  ├─ FILTER actions in .tst where action.requires ⊄ capabilities
  │     → SKIP or BLOCK with reason
  │
  ├─ EXECUTE test_file via TestExecutor
  │
  END
  │
  REPORT (include stage timeline + final stage)
```

### 6.1 Your example mapped

| Flag / suite | Detected shell | Action |
|--------------|----------------|--------|
| **uboot** tests | U-Boot | Run `uboot_*.tst` only |
| **linux** tests | Linux | Run `linux_*.tst` only |
| **linux** tests | U-Boot | Run `boot.enter_linux` → wait for Linux → (optional SSH) → run linux tests |
| **uboot** tests | Linux | Run `boot.enter_uboot` (reboot + interrupt) **or** SKIP/BLOCK if not configured |

---

## 7. DSL and ActionRegistry

### 7.1 Action metadata

Each registered action gains optional metadata:

```python
ActionMeta(
    name="NET_PING",
    stages=frozenset({"linux"}),
    requires=frozenset({"bash", "ping"}),
)
ActionMeta(
    name="UBOOT_MMC_INFO",
    stages=frozenset({"uboot"}),
    requires=frozenset({"uboot_console"}),
)
```

Executor behavior:

- Stage mismatch → **SKIP** (policy: `skip`) or **BLOCKED** (policy: `strict`).
- Missing `bash` → HDMI bash scripts BLOCKED unless `sh` fallback implemented.

### 7.2 Separate registries (optional)

- `ActionRegistry` Linux (current libs)
- `ActionRegistry` U-Boot (new `lib/uboot.py` — `UBOOT_MTEST`, `UBOOT_MMC_LIST`, …)

`embite.py` registers both; `StageManager` picks registry by `SessionContext.stage`.

---

## 8. BoardActions refactor

Introduce a small interface:

```text
DutSession
  connect()
  disconnect()
  detect_stage() -> StageInfo
  send_command(cmd) -> (stdout, stderr)   # linux exec
  send_interactive(line) -> buffer        # uboot serial
  capabilities() -> set[str]
```

Implementations:

| Class | Use |
|-------|-----|
| `SshLinuxSession` | Today’s `BoardActions` |
| `SerialInteractiveSession` | U-Boot + Linux on same UART |
| `CompositeSession` | Serial for uboot, SSH for linux after `then_connect_ssh` |

---

## 9. Reporting and logs

Log lines:

```text
[STAGE] detected=uboot confidence=high prompt_tail="=>"
[STAGE] transition enter_linux: sending "boot"
[STAGE] detected=linux after_transition=148s
[SKIP] tests/NET_read_only.tst — required_stage=linux (satisfied)
[SKIP] UBOOT_MMC_INFO — wrong stage (linux)
```

HTML: **Stage timeline** table + filter actions by stage in per-file sections.

---

## 10. Implementation waves (tie-in to roadmap)

| Wave | Deliverable |
|------|-------------|
| **A** | `SessionContext`, `detect_stage()` for **Linux SSH** only; tag suites with `stage: linux`; no-op filter (document only) |
| **B** | Per-action `stages`/`requires`; SKIP/BLOCK mismatches in executor |
| **C** | `SerialInteractiveSession` + U-Boot detection + `uboot_smoke` suite |
| **D** | `boot.enter_linux` transition + `factory` multi-stage suite |
| **E** | `boot.enter_uboot` (reboot + autoboot interrupt) — board-specific YAML |
| **F** | Requirements matrix **PLT-004** bootloader stage = Done |

---

## 11. Risks and mitigations

| Risk | Mitigation |
|------|------------|
| `exec_command` never shows U-Boot prompt | Use **serial** for Phase 1; SSH for Linux phase |
| Transition flaky | Timeouts, regex wait, retry policy in YAML |
| Board-specific boot cmds | All in `project.yaml`, not hard-coded in Python |
| Linux on serial vs SSH | `then_connect_ssh: true` after login prompt |
| Accidental destructive test wrong stage | **strict** mode BLOCKED; stage metadata on every action |

---

## 12. Summary

EmbITE should treat **stage (U-Boot vs Linux)** as a first-class input:

1. **Detect** after connect (banner + probes + capabilities).  
2. **Tag** suites/tests/actions with `stage` and `requires`.  
3. **Transition** when suite order demands it (your case: **linux flag + uboot shell → boot → linux → run tests**).  
4. **Report** stage timeline and skips transparently.

This extends the existing MVP without replacing DSL, suites, or HTML reports — it adds **StageManager**, **session transports**, and **YAML boot policy** above current `BoardActions`.

---

*See also:* `manual/EmbITE_Requirements_Matrix.xlsx` (P1-*, PLT-004), implementation waves in feasibility / CLI guides.