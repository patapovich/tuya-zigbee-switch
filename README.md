# Module firmware downloads

How often Zigbee2MQTT has downloaded the dimmer module firmware of this fork: the AVATTO
ZDMS16-2 and ZDMS16-1 builds (they carry [Open Dimmer](https://github.com/patapovich/open-dimmer)
for the dimming MCU) and the Tuya TS110E builds. Every build is a set of
[releases](https://github.com/patapovich/tuya-zigbee-switch/releases) (tags `zdms16-2-<build>`, `ts110e-3mpwqzuu-<build>`, `ts110e-1ch-<build>`, `ts110e-klt-<build>`),
and the OTA index files point at their files, so these are GitHub's download counts of those
files, less one each: every file is downloaded once soon after it is published, by something
automated (every file of every release has that one, the experimental ones too). A file
downloaded once in all shows 0.

- **Updates**: the normal image, an update from an earlier build of this firmware.
- **Conversions**: the `-from_tuya` image, a module converted from the Tuya stock firmware.
- **Forced**: the `-forced` image of the force index.

| Board | Updates | Conversions | Forced |
|---|---:|---:|---:|
| ZDMS16-2 | 17 | 29 | 1 |
| ZDMS16-1 (untested board) | 1 | 3 | 1 |
| TS110E 2-gang | 2 | 24 | 1 |
| TS110E 1-gang (experimental) | 0 | 2 | 0 |
| TS110E klt 2-gang (experimental) | 2 | 3 | 0 |
| TS110E klt 1-gang (experimental) | 0 | 0 | 0 |

The TS110E 2-gang image is also the one the experimental 2-gang names get. A ZDMS16-2 on a
build older than 1.2.0 downloads two images on its way to 1.2.0: the 1 MB flash map's
transition build (a row of its own below), then the normal build.

Counts as of 2026-12-24 14:25 UTC (the last change). `.github/workflows/ota-downloads.yml` on `main`
looks every 15 minutes, as far as GitHub runs it (it skips scheduled runs when busy, so
a count can wait a few hours), and GitHub's counts lag a few minutes. History, in GitHub's own
totals (each file's first download included): [history.csv](history.csv).

## Per build

Newest first. A build beyond the 10 newest is deleted when none of its files was ever
downloaded (by GitHub's own count, the first download included).

ZDMS16-1: updates / conversions / forced, `-` for a build without its images.

| Build | Released | Open Dimmer | Updates | Conversions | Forced | ZDMS16-1 |
|---|---|---|---:|---:|---:|---:|
| [1.2.0-81b92b4c](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.2.0-81b92b4c) | 2026-12-06 | 2.2.8 | 5 | 11 | 0 | 0 / 2 / 0 |
| [1.2.0-f91532a5](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.2.0-f91532a5) | 2026-12-01 | 2.2.8 | 1 | 12 | 0 | 0 / 0 / 0 |
| [1.2.0-0db0bef9](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.2.0-0db0bef9) | 2026-12-01 | 2.2.8 | 0 | 0 | 0 | 0 / 0 / 0 |
| [1.2.0-047e35ff](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.2.0-047e35ff) | 2026-12-01 | 2.2.8 | 0 | 0 | 0 | 0 / 0 / 0 |
| [1.2.0-7005a5d0](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.2.0-7005a5d0) | 2026-12-01 | 2.2.8 | 1 | 0 | 0 | 0 / 0 / 0 |
| [1.2.0-d3c55d7b](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.2.0-d3c55d7b) | 2026-12-01 | 2.2.8 | 0 | 0 | 0 | 0 / 0 / 0 |
| [1.2.0-03256f29](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.2.0-03256f29) | 2026-12-01 | 2.2.8 | 1 | 1 | 1 | 1 / 1 / 1 |
| [1.2.0-ebfc1d3d](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.2.0-ebfc1d3d) (1 MB transition) | 2026-11-30 | 2.2.8 | 2 | 0 | 0 | - |
| [1.1.3-d903f5ea](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.1.3-d903f5ea) | 2026-11-24 | 2.2.8 | 3 | 5 | 0 | - |
| [1.1.3-d983b68a](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.1.3-d983b68a) | 2026-11-21 | 2.2.6 | 1 | 0 | 0 | - |
| [1.1.3-09a180fa](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.1.3-09a180fa) | 2026-11-20 | 2.2.6 | 1 | 0 | 0 | - |
| [1.1.3-8ea2f5f2](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.1.3-8ea2f5f2) | 2026-11-20 | 2.2.6 | 1 | 0 | 0 | - |
| [1.1.3-2b74dd50](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/zdms16-2-1.1.3-2b74dd50) | 2026-11-20 | 2.2.5 | 1 | 0 | 0 | - |

## TS110E builds

A row per board of a build (its name links to the release); a board without an image
in a build has no row. The TS110E keeps its factory dimming MCU: no Open Dimmer in
these.

| Build | Released | Board | Updates | Conversions | Forced |
|---|---|---|---:|---:|---:|
| 1.2.0-81b92b4c | 2026-12-06 | [TS110E 2-gang](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-3mpwqzuu-1.2.0-81b92b4c) | 1 | 21 | 0 |
| | | [TS110E 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-1ch-1.2.0-81b92b4c) | 0 | 2 | 0 |
| | | [TS110E klt 2-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-81b92b4c) | 2 | 2 | 0 |
| | | [TS110E klt 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-81b92b4c) | 0 | 0 | 0 |
| 1.2.0-f91532a5 | 2026-12-01 | [TS110E 2-gang](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-3mpwqzuu-1.2.0-f91532a5) | 1 | 3 | 0 |
| | | [TS110E 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-1ch-1.2.0-f91532a5) | 0 | 0 | 0 |
| | | [TS110E klt 2-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-f91532a5) | 0 | 1 | 0 |
| | | [TS110E klt 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-f91532a5) | 0 | 0 | 0 |
| 1.2.0-0db0bef9 | 2026-12-01 | [TS110E 2-gang](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-3mpwqzuu-1.2.0-0db0bef9) | 0 | 0 | 0 |
| | | [TS110E 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-1ch-1.2.0-0db0bef9) | 0 | 0 | 0 |
| | | [TS110E klt 2-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-0db0bef9) | 0 | 0 | 0 |
| | | [TS110E klt 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-0db0bef9) | 0 | 0 | 0 |
| 1.2.0-047e35ff | 2026-12-01 | [TS110E 2-gang](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-3mpwqzuu-1.2.0-047e35ff) | 0 | 0 | 0 |
| | | [TS110E 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-1ch-1.2.0-047e35ff) | 0 | 0 | 0 |
| | | [TS110E klt 2-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-047e35ff) | 0 | 0 | 0 |
| | | [TS110E klt 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-047e35ff) | 0 | 0 | 0 |
| 1.2.0-7005a5d0 | 2026-12-01 | [TS110E 2-gang](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-3mpwqzuu-1.2.0-7005a5d0) | 0 | 0 | 0 |
| | | [TS110E 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-1ch-1.2.0-7005a5d0) | 0 | 0 | 0 |
| | | [TS110E klt 2-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-7005a5d0) | 0 | 0 | 0 |
| | | [TS110E klt 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-7005a5d0) | 0 | 0 | 0 |
| 1.2.0-d3c55d7b | 2026-12-01 | [TS110E 2-gang](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-3mpwqzuu-1.2.0-d3c55d7b) | 0 | 0 | 0 |
| | | [TS110E 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-1ch-1.2.0-d3c55d7b) | 0 | 0 | 0 |
| | | [TS110E klt 2-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-d3c55d7b) | 0 | 0 | 0 |
| | | [TS110E klt 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-d3c55d7b) | 0 | 0 | 0 |
| 1.2.0-03256f29 | 2026-12-01 | [TS110E 2-gang](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-3mpwqzuu-1.2.0-03256f29) | 0 | 0 | 1 |
| | | [TS110E 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-1ch-1.2.0-03256f29) | 0 | 0 | 0 |
| | | [TS110E klt 2-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-03256f29) | 0 | 0 | 0 |
| | | [TS110E klt 1-gang (experimental)](https://github.com/patapovich/tuya-zigbee-switch/releases/tag/ts110e-klt-1.2.0-03256f29) | 0 | 0 | 0 |

## Notes

- 2026-11-20: the one update of 1.1.3-2b74dd50 counted here was a test.
