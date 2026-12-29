# M2 sleep and device power diagnostics

Enabling M2 energy telemetry also installs a system sleep observer. It runs
only around sleep, before the sleep target and on its release. The service
uses a dynamic user, private state and no network access. The sleep target
does not require successful collection. No settings, inhibitors, wake
timers or kernel power states are changed.

```sh
m2air-sleep now
sudo m2air-sleep history
sudo m2air-sleep raw
journalctl -u m2air-sleep.service -b
```

The first command works without a sleep cycle. It reads device runtime PM
status, active and suspended milliseconds, CPU power-down residency,
connector and USB-C power state, wake counters, battery and kernel settings.
Run it with sudo for the optional generic power-domain summary if debugfs
is already available. Unsupported runtime PM or unavailable counters are
unknowns. A device marked active before sleep may power down during sleep.
Neither endpoint reports its continuous residency while asleep.

History and raw output use private JSON records in /var/lib/m2air-sleep,
bounded to the last 96 attempts. Keep them local. An interrupted cycle
retains a pre record. Pairing uses one systemd invocation and a matching
boot ID. A new boot cannot complete an earlier attempt. The success and
failure counters are kernel deltas. A failed_freeze increment means the
kernel could not freeze tasks. Check the kernel journal locally for blocked
I/O before diagnosing device resume. A successful cycle may have an empty
wake IRQ. event_count increases include ordinary events before or after
suspend. Treat them as leads only. wakeup_count is stronger evidence.
The mem_sleep field lists supported and selected modes for mem. Check
the actual mode in the kernel journal, since writing freeze bypasses that
selection.

Elapsed seconds use the difference between CLOCK_BOOTTIME and
CLOCK_MONOTONIC, excluding time spent awake and wall clock changes.
Energy requires one successful cycle and battery discharge at both
endpoints. Connecting power between observations, battery gauge changes
and sleep transitions can bias the estimate. Watts require at least five
minutes and positive measured loss. Compare with the independent
user-level m2air-power sleep report and filter out unstable power,
different peripherals or mixed kernel and generation pairs.

For a supervised test save work, keep a known-good boot generation, and
record kernel, sleep mode, initial battery and peripheral state. Start with
unplugged s2idle. Repeat three comparable long cycles on battery before
comparing drain. Test charger only, display only, and both separately
for resume reliability. Never infer battery watts from the AC cycles.
Verify the boot ID and display restoration after each attempt. Stop after
any failed resume. Check [Aurora issue 7130](https://github.com/aurora-silicon/linux/issues/7130)
before attempting native sleep on a J413. A successful test of another
kernel does not establish safety on this one.
