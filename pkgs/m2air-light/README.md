# Ambient light on the M2 Air

Set `omarchnix.hardware.m2air.adaptiveBrightness.enable = true`. The user
service starts with the graphical session and samples Apple's IIO ambient
sensor every six seconds while visible. Automatic targets start at 12%
or above and can reach 100%. AC adds eight percentage points indoors.
Keyboard light fades as ambient light increases. These curves are initial
estimates pending paired readings and comfort feedback.

- `m2air-light status` reads current lux, visibility and preferences.
- `m2air-light offset -5` subtracts five percentage points from the display
  target. The allowed range is −25 to +25.
- `m2air-light manual` and `m2air-light keyboard-manual` pause automation
  independently. Existing brightness keys and slider writes also select
  manual control when the service observes the change.
- `m2air-light auto` and `m2air-light keyboard-auto` resume adaptation.
  Preferences persist in the user's XDG state directory under `m2air-light`.

A panel blanked to zero stays off. Hypridle owns temporary dimming and
restore. Missing sensor readings leave controls untouched. The service
uses the existing brightnessctl permissions and checks the actual value
after every step. Inspect errors with `journalctl --user -u m2air-light`.

For fixed-brightness experiments, stop the service with
`systemctl --user stop m2air-light`, select a brightness and record its
sysfs readback. Restore the desired level before restarting the service.
