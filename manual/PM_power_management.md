# Power management (PM) validation

EmbITE PM tests inspect Linux power interfaces over SSH. They are **read-only**: they do not change CPU governors, trigger suspend, or alter policy.

## What PM validation covers

| Area | DSL | Source on DUT |
|------|-----|----------------|
| Capability inventory | `PM_LIST`, `PM_DETECT` | sysfs presence, `vcgencmd`, CPU count |
| CPU DVFS | `PM_CPU_INFO` | `/sys/devices/system/cpu/cpu*/cpufreq/` |
| CPU idle | `PM_CPU_IDLE` | `/sys/devices/system/cpu/cpu*/cpuidle/` |
| Thermal | `PM_THERMAL` | `/sys/class/thermal/thermal_zone*` |
| Throttling | `PM_THROTTLE` | `vcgencmd get_throttled` (Pi), cooling devices |
| Power supplies | `PM_POWER_SUPPLY` | `/sys/class/power_supply/` (often empty on SBCs) |
| Suspend info | `PM_SUSPEND_INFO` | `/sys/power/state`, `mem_sleep` (no suspend executed) |

## Raspberry Pi 5 notes

- **`vcgencmd get_throttled`** reports under-voltage and frequency cap history (bits documented by Raspberry Pi).
- Many Pi images expose **cpufreq** and **thermal_zone0**; **power_supply** may be absent on mains-powered setups.
- Suspend (`mem`) may be listed in sysfs but is **not** exercised by EmbITE (SSH would drop).

## Test suites (raspberry_pi5)

| Suite | File(s) | Purpose |
|-------|---------|---------|
| `pm` | `PM.tst` | Full PM read-only pass |
| `pm_inventory` | `PM_inventory.tst` | Interfaces + suspend + power_supply |
| `pm_cpu` | `PM_cpu.tst` | Governors, frequencies, idle states |
| `pm_thermal` | `PM_thermal.tst` | Temperatures + throttle flags |

```bash
export EMBITE_DUT_PASSWORD='...'
python -m src.embite projects/raspberry_pi5 --suite pm
python -m src.embite projects/raspberry_pi5 --suite pm_cpu,pm_thermal
python -m src.embite projects/raspberry_pi5 --suite pm_read_only
python -m src.embite projects/raspberry_pi5 --suite validation
```

`validation` runs OS + USB inventory + HDMI + `PM_read_only` (no P/C idle states).

## Optional `project.yaml`

```yaml
pm:
  # Reserved for future expectations (max temp, governor allow-list).
  {}
```

## Out of scope (MVP)

- Writing governors or energy-performance preference
- Forcing suspend/resume or watchdog wake
- PCIe/USB link power management
- Battery charge cycling

These can be added later with explicit `pm` policy flags and manual approval steps.