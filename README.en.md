# Lüftungsmanager · Ventilation reminders for Home Assistant

[Deutsch](README.md) · [Changes](CHANGELOG.md)

Opening a window or door starts a room-specific check. The German-language sidebar panel shows the remaining time, open contacts and warnings. Processing runs in Home Assistant. Heating and windows are never controlled.

Use **Räume → Räume sortieren** to move rooms with the arrows and save the order across devices. Active warnings take priority in the overview. Room and settings cards share the same height within each row.

## Multiple outputs

In **Einstellungen → Ausgabeziele**, add tablets and media players independently. Each tablet can wake its own screen and bring its app to the foreground. Choose a chime in the media browser or enter a URL. Priority and mute rules are under **Erweiterte Einstellungen**. A percentage helper applies to players reporting volume. Previous levels are restored individually.

**Benachrichtigung testen** sends real notifications using the current selection without saving, even in observation mode. It can interrupt playback. Active alerts and priority rules block the test.

## Install

1. Back up Home Assistant. For a customized installation read the migration notes below first.
2. In **Settings → Marketplace → Add from link**, enter `Dayrusher/ha-lueftungsmanager`, choose Integration and download it. This requires a GitHub connection. A custom link does not imply a listing in the default catalog.
3. Alternatively copy `custom_components/lueftungsmanager` from the source archive into `/config/custom_components/lueftungsmanager`. The manifest must be directly inside this folder.
4. Restart Home Assistant. In **Settings → Devices & services → Add integration**, search for **Lüftungsmanager**.
5. Open **Lüftungsmanager → Einstellungen** and choose the outdoor temperature sensor. Keep **Beobachtungsmodus** enabled to test without external alerts.

## Configure a room

Open **Räume → Raum hinzufügen**. Enter a name, add at least one binary contact and save with **Speichern**. The state `on` must mean open. Under **Bearbeiten** choose **Fenster** (window) or **Tür** (door) for each contact. This only changes icons and counts. The separate **Schlafprüfung** checkbox includes the contact in the list for a bedtime check. Temperature and humidity sensors are optional. Humidity is display-only.

Below 18 °C outdoors a ten-minute timer starts. From 18 through 25 °C airing is unlimited. Above 25 °C it is unlimited only if the outdoor air is cooler than the room. A missing, invalid or stale reading immediately requires timed airing. Other transitions require 120 seconds of stable conditions by default. Thresholds, durations and maximum reading age are configurable.

A second open window in the same room keeps the first deadline. Extend an overdue timer or acknowledge it with **Quittieren** until all contacts close. Unknown contacts do not count as closed. A manual ten-minute reminder runs separately. The global pause lasts twelve hours by default and can end early.

## Optional alerts

- Configure a Browser Mod browser ID for shared popups. Card Mod provides button styling.
- Supply a dedicated media player and a reachable URL for your own chime. Optional fields accept a percentage volume helper, screen switch and foreground button.
- Supply a compatible TTS entity for German speech. Cloud providers may receive your message. With both outputs enabled, speech follows the chime after two seconds. The default wait after the announcement is 30 seconds. Disable observation mode after verifying the targets.
- A nonempty priority to-do list or active inhibit entities suppress alerts. For a separate bedtime automation, read `state_attr('sensor.lueftungsmanager', 'sleep')` once and check those contacts directly. No household-specific bedtime script is included.
- Use only with trusted users. Sensor attributes expose configuration including IDs, text and media URLs. Do not enter credentials or signed links.

## Upgrades and recovery

New installations have no predefined devices. Before upgrading a customized build, enable observation mode and back up the original code and Home Assistant configuration. Re-enter output targets, volume helper and priority conditions after upgrading. Restore a private Home Assistant backup for exact recovery. Git does not contain your saved mappings, scripts or audio files.

Run `python -B test_manager.py` for logic and simulated output tests. Run `node --check custom_components/lueftungsmanager/panel.js` for JavaScript syntax. Verify one real contact and the intended alert device before relying on notifications. The portable build has limited hardware testing.
