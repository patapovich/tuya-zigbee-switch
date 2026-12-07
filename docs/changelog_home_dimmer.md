# home-dimmer builds

Short summary per module firmware build of this branch: the dimmer builds (the AVATTO ZDMS16-2 /
ZDMS16-1 with Open Dimmer, the open-source firmware of their PY32F002A dimming MCU, carried, and
the Tuya TS110E), built on `home-dimmer_build`. Each heading is the build as Zigbee2MQTT shows it (`swBuildId`) with its
date and the Open Dimmer version it carries. "Next" collects what the next build gets.

A change that reaches no image (the converter, the quirk, the docs) makes no build: the module
firmware and the OTA index stay as they are, so no unit is offered an update to the same
firmware. Its section is "Converter, quirk and docs update (date), firmware stays <build>"
(`helper_scripts/firmware_change.py` decides, `home_dimmer_changelog.py kept` writes it).

The fork's py32-bump workflow turns "Next" into the section of the build it starts, with the
carried Open Dimmer version, and opens an empty "Next"
(`helper_scripts/home_dimmer_changelog.py`). A build by hand gets its section the same way:
`home_dimmer_changelog.py stamp --build 1.2.0-<id> --carries X.Y.Z`. The upstream feature
changelog is [changelog_fw.md](changelog_fw.md); Open Dimmer's own changes are in its
[release notes](https://github.com/patapovich/open-dimmer/releases).

## Next

## Converter, quirk and docs update (2026-12-07), firmware stays 1.2.0-81b92b4c

- No firmware change. CI: a change of the converter, the quirk or the docs alone no longer
  makes a new build. The Zigbee firmware's file version grows with every commit, so each such
  build offered every unit an update to the same firmware (1.2.0-0db0bef9, -f91532a5 and
  -81b92b4c). Now the build branch keeps its images and OTA index, and only the converters,
  the quirk and the supported devices list are made anew.

## 1.2.0-81b92b4c (2026-12-06), carries Open Dimmer 2.2.8

- No firmware change. ZHA quirk: the MCU flasher's two lists are empty again after each
  choice. Home Assistant does not send an option that is already selected, so a confirmation
  that ran out or a job to start again could not be chosen a second time without picking
  another entry first (open-dimmer issue #3).
- Docs: ZHA has run on hardware: a user converted a ZDMS16-2 and installed Open Dimmer under
  ZHA (open-dimmer issue #3). The TS110E under ZHA is untried.

## 1.2.0-f91532a5 (2026-12-01), carries Open Dimmer 2.2.8

- No firmware change. ZHA quirk: an AVATTO ZDMS16 shows its dimming MCU's version, firmware
  (also an Open Dimmer install that runs, failed or waits for a power cycle), build and Open
  Dimmer's health report, and has the two-wire link's job list, its confirmation and its
  status (hidden at first), as Zigbee2MQTT's `mcu_flasher`. A job that writes runs only after
  its confirmation, as in Zigbee2MQTT. The texts are held to the converter's by tests.
- Docs: under ZHA, too, Open Dimmer installs by itself and updates with the Zigbee firmware
  (the page said the install took Zigbee2MQTT). The update to bootloader v3 is no longer a
  step: no module outside has v2.

## 1.2.0-0db0bef9 (2026-12-01), carries Open Dimmer 2.2.8

- No firmware change. Zigbee2MQTT converter: a ZDMS16 module on a build before 1.2.0 shows
  **Flash size** (`flash_size`, diagnostic) on its page: the check before the update to
  1.2.0, which needs 1 MB (`512 KB: do not update to 1.2.0` otherwise). Zigbee2MQTT reads it
  when it starts with the new file, when the module announces itself, at configure and with
  the field's refresh button; the field goes away with the update. Before, the check was an
  MQTT message sent by hand, and the guide also named Zigbee2MQTT's Dev console, which cannot
  read an attribute it has no name for.
- The notice Zigbee2MQTT and Home Assistant show with the first of the two updates to 1.2.0
  names that check.
- Docs: nothing in an update needs an attribute read by hand any more; the two start-up
  reports (`0xff55`, `0xff60`) stay as a closer look for a bug report, with how to read them.

## 1.2.0-047e35ff (2026-12-01), carries Open Dimmer 2.2.8

- Docs: the TS110E pages no longer describe updating from builds before 1.2.0 (none was
  published); ts110e.md says how a later update goes.
- No firmware change. ZHA quirk: a dimmer's minimum and maximum level no longer show twice
  (ZHA has numbers of its own for them since Home Assistant 2026.3), and the quirk loads
  without deprecation warnings on Home Assistant 2026.11.
- What ZHA gets from a dimmer is now tested with ZHA itself in front of the firmware built
  for a PC, for every dimmer build, and listed in
  [updating.md](updating.md#dimmers-under-zha). Not tested on hardware.
- ZHA quirk: the dimmers' settings (Open Dimmer's on the AVATTO boards, the module's own on
  the TS110E) are now settings in ZHA too, the wall switch gestures are events and device
  triggers, and the start-up behaviour list no longer offers a toggle (a dimmer has none).
  Not there: `mcu_flasher` and the custom curve's table. After the new quirk file, restart
  Home Assistant and use Reconfigure on the device.
- Zigbee2MQTT converter: the published `switch_custom.js` has no indentation and no comment
  lines any more (0.87 MB instead of 1.27 MB; the same code). Zigbee2MQTT publishes the whole
  file in one MQTT message, and a broker with a 1 MB message limit (EMQX by default) refused
  the larger one ([known issues](known_issues.md)). The readable text is the template, or
  `make_z2m_custom_converters.py --pretty`. Download the converter again.
- The warning of an untested board and its update notes link to the guide under its new
  name (`INSTALL-ZDMS16-UNTESTED.md`).

## 1.2.0-7005a5d0 (2026-12-01), carries Open Dimmer 2.2.8

- No firmware change. Two tests of the fork's own CI read the build workflow as `home-dimmer`
  has it and failed on the build branch after every build; they now take either.

## 1.2.0-d3c55d7b (2026-12-01), carries Open Dimmer 2.2.8

- No firmware change. The update warning of the experimental klt names (`_TZ3210_pagajpog`,
  `_TZ3210_ngqk6jia`) no longer says a wired flash takes a unit back: the stock image is public,
  but nobody has tried it.
- supported_devices.md shows the tested ZDMS16-2 names and the tested TS110E as mostly supported
  instead of in progress (the untested and experimental names stay in progress).
- Docs: the TS110E page says where it differs from Open Dimmer's feature page (the fade and hold
  times go to 60 s, `mcu_ramp`, the start boost's level and fade), warns about a large
  `lamp_compensation` and lists `nwk_command_security` and the downlink hint point by point;
  dimmer problems go to [open-dimmer's issues](https://github.com/patapovich/open-dimmer/issues)
  (readme, known issues, the update guide); endpoints.md names Identify and Multistate Input on
  the light endpoints; porting.md has the one-channel `HK` form and the `SW` token;
  device_db_explained.md the fields of the untested and experimental boards; changelog_fw.md
  files what was "Upcoming" under 1.2.0.

## 1.2.0-03256f29 (2026-12-01), carries Open Dimmer 2.2.8

**In short** (the details follow):

- **1 MB flash layout for the ZDMS16-2.** The firmware's slot grows from 208 KB to 256 KB, and the
  module keeps its network and settings. A one-way move with two updates in a row from an earlier
  build (a transition build, then the normal builds), for Zigbee modules with 1 MB of flash only
  (every ZDMS16-2 seen so far). A conversion from the stock firmware stays one update. How:
  [updating.md](updating.md#avatto-zdms16-2-two-updates-to-120).
- **Fixes from field reports:** the network frame counter is never lowered at start-up; a module
  whose own network commands went out unsecured repairs itself (new diagnostic
  `nwk_command_security`); the module restarts after it has left a network; the dimming MCU is
  updated by build number (new diagnostic `mcu_build`).
- Fixes backported from the newer Telink Zigbee SDK 4.0.x.
- Attribute reports ask for an acknowledgement, so a report lost on the way is sent again.
- Routing-table requests are answered (Zigbee2MQTT's network map shows the module's routes); only
  the transition build leaves that out.
- **Bound remotes:** `remote_hold_like_wall_switch` and `remote_double_tap` per channel, and one
  channel can follow the other's wall switch (`follow`):
  [Open Dimmer's FEATURES.md](https://github.com/patapovich/open-dimmer/blob/main/docs/FEATURES.md).
- **Tuya TS110E 2-gang dimmer** (`_TZ3210_3mpwqzuu`, ZH-Z06), new. It keeps its factory dimming
  MCU; the Zigbee module does the fades, holds, curves, wall switches and gestures itself, with
  the same settings as a ZDMS16-2 with Open Dimmer as far as that hardware allows:
  [ts110e.md](ts110e.md).
- **Built, untested:** the 1-channel AVATTO ZDMS16-1 and the ZDMS16-2 names `_TZE204_fjms2pi9` /
  `_TZE284_fjms2pi9`, which the default OTA index offers
  ([other-boards.md](https://github.com/patapovich/open-dimmer/blob/main/docs/other-boards.md));
  three more two-channel TS110E names, the one-channel TS110E and the "klt" TS110E, in the
  experimental index only ([ts110e.md](ts110e.md#other-names-experimental)). No unit of any of
  them has been converted.

**In detail:**

- The ZDMS16-2 build moves to the Telink SDK's 1 MB flash map: its slot is 256 KB (0x40000)
  instead of 208 KB (0x34000). As long as every build also makes its `-from_tuya` file (capped at
  0x37000, 220 KB) that is the build's limit: about 9 KB of room today (with the entries below
  that only the 1 MB map has room for); the whole 46 KB once the conversion goes over to the
  pinned transition's `-to1m-from_tuya` file. It reports a new OTA image type, 47123, for all
  three ZDMS16-2 boards (one image; the alias boards' duplicate 47121 is gone). A one-way move
  done with two OTA updates per module:
  - the transition build (`-to1m.zigbee`, built once and kept: its index entries are pinned,
    zigbee2mqtt/ota/pinned_router[-FORCE].json, and CI merges them after every run's builds). Its
    header carries the 512 KB builds' type 47120 (and a `-to1m-47121` copy), so they take it.
    At its first start-up, before the stack starts, it copies the 512 KB map's NV (network, keys,
    bindings, scenes, reporting, every setting, the factory identity) entry by entry into the
    1 MB map, moves the frame counter on by 1024, carries a pending factory reset, checks the
    copy and then erases the old areas. A power cut at any step only means another attempt (an
    append-only log at 0xFD800; after 8 failed attempts it keeps the settings without the network,
    after 10 it starts empty). Basic 0xff60 (read only) tells the result. It leaves out the SWD
    master and the carried bootloader (to fit the 512 KB map's limit): the SWD install and
    `update_bootloader` wait for the next update; an armed job stays armed. As the 512 KB-map
    builds, it also has no trust centre link key check, no Mgmt_Rtg_rsp, no downlink hint and no
    remote hold like the wall switch and no remote double tap (below): the normal builds have them;
  - then the normal builds (image type 47123), which a migrated module takes as usual.
  A conversion from the stock firmware stays one update (`-from_tuya`, up to 0x37000), the SWD
  install included. Basic 0xff60 flag 0x40: a normal 1 MB build started empty on a module whose
  512 KB map NV is still there (the wrong image, e.g. through an `i47123` token); that NV is
  left alone (the transition can still move it). Only for Zigbee modules with 1 MB of flash (every ZDMS16-2 seen so far): on
  a 512 KB one the 1 MB map hangs at the start-up (SWS only). The `i<n>` config token no longer
  changes the image type of a 1 MB map build. The TS110E and every other board stay on the
  512 KB map: the move changes none of their images.
- The NWK frame counter's floor (0x10000000, since 1.1.3-ab06b9a0) comes after the counter is
  loaded from flash (in `bdb_init()`). Before it ran on a counter not loaded yet and wrote
  0x10000000 at every start-up: two start-ups in a row off the network (a reset, then a power
  cut before the join) put the counter back to 0x10000000, below frames already sent, so the
  routers around dropped the module's frames as replays until it caught up; and a module still
  below the floor was not raised. Now a counter below it is raised once (written twice: the
  SDK's load takes a lone jump for a bad write and goes back), and above it nothing is written
  at a start-up, as in the SDK (no more sector change at each start-up).
- The module's own NWK commands (link status, route requests / replies / records, network
  status, leave) are secured again when its saved security record lost the stack's "secure
  all" flag: the stack sets it only at a factory-new start-up and otherwise restores the record
  as it is, so a record saved once without it (an early W4c test build took the factory record
  over unchanged; the release take sets the flag) kept those commands unsecured through every
  restart, leave and join while data stayed secured, and routers of this firmware drop them:
  the coordinator lost its routes to the module and its downlink became intermittent. The flag
  is checked after every start-up and every join or rejoin, put back and saved (once). Such a
  record also kept two more fields of the same byte wrong, and they are put right with the flag:
  an active key slot past the two key slots (a factory byte still as it was taken: the stack
  then read the network key from past the record) becomes slot 1, the factory one; and the
  global link key flag 0 becomes this firmware's default (without it the start-up never pointed
  the trust centre link key at this build's). So the record found on a unit (0x15) and a factory
  byte still in NV (0x35) both become 0x5D, as a join of this firmware leaves it.
  `nwk_command_security` (Basic 0xff5d, diagnostic, read at configure): unsecured, secured,
  repaired_at_start, repaired_at_join (the last two until the next restart). A unit paired before
  needs a Reconfigure once: it shows no value until then (the module reports the attribute only
  for `tc_link_key_stale`, which only the normal builds on the 1 MB map have, below). Debug
  builds (MCU_DUMP=1): Basic 0xff5e makes the fault on purpose for the bench (0xA1 RAM, 0xA2 RAM
  and NV, 0xA3 RAM then a network reset).
- A network reset or the coordinator's remove restarts the module 1 s after its leave (the
  lamp stays as it is: the MCU drives it), and it steers no network until then, so the next
  join starts from a factory-new start-up, as the SDK's own router app does after a leave.
  Before, the stack's leave emptied the NV and set the stack up again in place, but the
  security record is set up only at a start-up, so a join straight after the leave saved
  whatever RAM held (how the record without the "secure all" flag above stayed after resets).
  Every reset source ends there: the module button and the wall switch presses (the MCU's reset
  request), the coordinator's remove, a failed trust centre link key exchange after a join. A
  reset of a module that is on no network does not restart it; a restart comes up factory new,
  so repeated resets restart once. Debug builds: the 0xA3 test reset stays a leave in place
  (its join shows the repair). Only the ZDMS16-2 and TS110E builds (their lamps stay through a
  restart of the module); other boards keep the leave in place.
- W4c: a module converted before the marker came (an intact factory NV, no marker) and on a
  network of its own since gets the marker at a start-up. Without it a reset, then any start-up
  before the join (now the restart after the leave), took the old factory network back instead
  of coming up factory new.
- W4c: the take checks the factory security record before it writes anything, and maps it.
  - The factory firmware keeps the security level in bits 0-3 of byte 0x3E, "secure all" in
    bit 4 and the active key slot in bits 5-6; this SDK in bits 0-2, 3 and 4-5. The take read
    the slot from this SDK's bits and so always took slot 1 (the factory "secure all" bit): a
    module whose network key sat in slot 0 came up with no usable key. Now the slot is the
    factory one, "secure all" is set, and the record is refused (the module joins again) when
    that slot does not hold the active network key, the level is not 5 or the record names no
    trust centre (zero or all FF).
  - The trust centre link key type is checked against the key pair. A unique key (after the
    factory firmware's key exchange) needs this trust centre's pair, unverified or verified;
    without one the stack sent a joining child's Update Device only encrypted with a key the
    trust centre does not have, and joins through the module failed without a word. Then the
    global type is taken (Update Device also with the network key alone) and the pair is not;
    an unknown type, which sent none, too. Basic 0xff55's `found` bit 4 says so.
  - The factory NV's key pairs are read in the SDK's 1 MB layout: two 16 KB sectors (0xE6000,
    0xEA000) and a 3 KB index. The parser read 4 KB sectors and a 1 KB index there, so it saw
    only the first copies of the pair (up to 0xE6FFF) and never the second sector: it could
    take an older pair or none.
  - Debug builds (MCU_DUMP=1), which take the factory copy again after a wipe, do not take it
    once the module has been on a network of its own since (a join by steering, or a start-up
    on another address or PAN than the copy, also after a release build's join): the join
    exchanged a new link key with the trust centre, which may no longer accept the copy's (a
    module so re-taken relayed no joins; whether that key is why is not settled). Nor after a
    leave of its own (a reset, the coordinator's remove, which may drop the module and its key):
    the restart after the leave took the network that had just removed it, came up joined on it
    and never steered, so only a programmer got the module out. Result 8 (stale) in 0xff55. The
    bench's wipe 0xA7 (0xA8 with the factory-reset flag) forces the next take.
  - Debug builds (MCU_DUMP=1) of the ZDMS16-2 fit with the 1 MB map (the first entry): its
    debug transition about 8 KB below the 512 KB map's limit (0x34000), its debug normal build
    well below its slot (0x40000; its `-from_tuya` file about 6 KB below 0x37000). So the
    bench checks of 0xff5e, the wipes 0xA7 / 0xA8 and the stale result can be done on a ZDMS16-2
    over OTA too. The TS110E's debug build fits as well (about 10 KB left).
- TS110E builds from this branch and the ZDMS16-2's normal builds on the 1 MB map (not its
  transition build: left out there for room on the 512 KB map): joins through a module that the
  trust centre no longer reads are told. After its own key exchange the module's trust centre
  link key is unique, and the stack sends a joining child's Update Device only encrypted with it;
  a trust centre that holds another key for the module (it gave it a new one at a later join, a
  debug W4c take brought an older one back) drops it, never sends the network key back, and no
  device joins through the module, without a word. Nothing is sent to find out: after such an
  Update Device the module waits 2 s for the trust centre's tunnel, and 3 in a row without one
  make `nwk_command_security` say `tc_link_key_stale` (Basic 0xff5d value 4), reported to the
  Basic cluster's bindings. Only while the coordinator has joining open through the module
  (Zigbee2MQTT's "permit join" for all or via the module alone, and the module's permit of it
  still runs): when another router opened joining, the module cannot tell whether the trust
  centre takes joins at all, and a removed device's trust centre rejoins go on whether anything
  permits or not. A tunnel or a join of its own ends it, a restart starts over (RAM only). When
  the value says stale and devices still cannot join through the module, re-pair it.
  A TS110E paired before needs a Reconfigure once: the converter binds its Basic cluster at
  configure, and without that
  bind the report never reaches Zigbee2MQTT. A ZDMS16-2 has that bind from configure with Open
  Dimmer or the SWD master (the SW token, on by default); with a stock MCU and neither, only a
  read shows the value. Bench builds (`UPDDEV_PLAIN_COPY=1`, only with `MCU_DUMP=1`: make stops
  otherwise; off by default, not tried on hardware) also send the Update Device with the network
  key alone, as with a global key.
- W4c (a conversion keeps the network): the take clears the SDK's factory-reset flag
  (`CFG_FACTORY_RST_CNT`, 0x79000 in the 512 KB map) when it is not blank. A factory firmware's
  OTA client can download the conversion image over it (the TS110E's stores the image at
  0x70000..0x9C000), and `zb_init()` takes any byte there for a factory reset cut short and
  finishes it, emptying the network just taken: the module came up factory new and needed
  Permit join (seen on a TS110E; a ZDMS16-2 only if its factory firmware stages the image there).
- The same level again during a transition (a scene or an automation that fires twice) leaves
  the module's idea of the transition as it runs, as Open Dimmer keeps the move: a Stop, Step
  or Move after it acts from where the light is, no longer from a transition started again.
- Channel follow: L2 can follow L1's wall switch, or L1 L2's (`follow`, `follow_on_level`,
  `follow_off_level`; genOnOffSwitchCfg 0xff17..0xff19 of the follower, kept in NV). At the
  leader's wall switch on the follower goes to its follow on level (default 254), at its off or
  its countdown's end to its follow off level (0, the default: off). Not on the network's
  commands. With Open Dimmer 2.2 configure reads the settings: a unit on an earlier build
  needs a Reconfigure, else they show as unknown until read.
- Release tooling only (no change in the image): the release step can publish one board's
  images (`--bin-dir`), so a TS110E build next to the ZDMS16-2 one gets its own release instead
  of stopping the step.
- Build tooling: a build of a tree that differs from its commit in what goes into the image
  (changed or new files under `src/`, the board database, `board.mk`, `VERSION`,
  `NVM_MIGRATIONS_VERSION`) gets a `+` after the hash in its build id (`swBuildId`, e.g.
  `1.1.3-8b465267+`) and its file names, so a unit running it does not show the commit's id.
  CI builds a clean checkout: no `+`.
- `mcu_build` (Basic 0xff5f, uint16, diagnostic): the build Open Dimmer said in its identity
  answer, reported to the Basic cluster's bindings right after the version at every such answer
  and read at configure; shown for any Open Dimmer, no value for a 2.1.x app (it says none) or
  a stock MCU. A unit paired before shows it after a Reconfigure, or at the next identity
  answer (a restart of the module or the MCU) through the Basic bindings it has. Two builds of one version (a test build of 2.2.8 and the 2.2.8 release both show
  `mcu_version` 2.2.8) differ only there. `mcu_version` stays as it was. The update decision
  already went by the build and is now pinned by tests with the carried image: a newer carried
  build is offered with the same version, never the same or an older one, whatever the version
  bytes.
- Fixes of the Telink Zigbee SDK 4.0.x taken into this firmware, which stays on SDK 3.7.2.0
  (4.0.x does not support the 512 KB flash map):
  - the ACK of a received frame no earlier than 160 us after the frame's end (SDK 4.0.2.0,
    "optimize ACK sending timing to improve compatibility"); the old wait after the switch to
    TX stays too, so an ACK never goes earlier than before;
  - the ACK to a sleepy child's Data Request has the pending bit while the child's frame is
    already being sent (SDK 4.0.x's library): before, the child could go back to sleep with a
    frame still queued for it;
  - 5 s instead of 2 s for the network key after an association join or a secure rejoin
    (SDK 4.0.1.0);
  - NWK status indications handled as the SDK's sample apps do (3.7.2.0 and later; the module
    left them unhandled): a neighbour whose frame counter started over (a factory reset, a
    reflash) is heard again after 10 dropped frames instead of never until the network key
    changes, and a frame under a network key the module lacks starts a trust-centre rejoin (at
    most every 15 minutes).
  - NV: a failed write of the outgoing frame counter is retried in the other sector; the retry
    took "sector 0xff" before, so it erased sector 0 whether it was the live one or not and
    marked an address in another NV module's sector header invalid. A setting whose last write
    step failed is reported as failed instead of its previous copy being dropped (it was lost);
  - a network join the stack cannot start (NWK busy, no buffer) ends the pairing attempt
    instead of leaving it in progress, which refused every later pairing until a restart.
  - the receiver settles 85 us before a clear channel assessment (SDK 4.0.2.0): the channel's
    level was sampled at once, a stale reading right after a send;
  - a Confirm Key from the trust centre counts only while pairing (SDK 4.0.x): one that came late
    or twice cleared the joined module's "authenticated" and "on a network" flags;
  - Mgmt_Rtg_req is answered from the routing table (SDK 4.0.x), so Zigbee2MQTT's network map
    shows these routers' routes (it was "not supported"). The ZDMS16-2 answers it in its normal
    builds on the 1 MB map; its transition build leaves it out (for room on the 512 KB map) and
    answers "not supported", so the network map shows no routes from a unit on it; the TS110E
    and every other router answer it;
  - stack exceptions: the SDK's sample apps restart on every one, the module went on after it.
    It now restarts on those that leave the stack broken (a task the full task queue dropped
    with its buffer freed, a buffer freed twice or outside its pool, a timer that could not be
    added, a stack overflow, the MAC's own state checks). On the ZDMS16-2 the lights stay as they
    are (Open Dimmer keeps the level; the module asks for it after the restart). The last such
    exception since the power-up is Basic 0xff5c (its event code, 0: none), on the ZDMS16-2 and
    the TS110E. The TS110E's virtual MCU keeps the lights' on/off state for a warm start in
    another retained register, so that state survives an exception restart; a level changed in
    the last minute, and a fade or hold that was running, come back as last saved (as after a
    watchdog reset: the level is saved 60 s after a change while lit).
  The SDK files are taken with small patches (src/telink/patch_sdk/<path>.patch, sdk.mk
  SDK_PATCHED); everything else in them is compiled as before. SDK 4.0.2.0's key exchange
  timeout fix mends a 4.0.1.0 regression that 3.7.2.0 does not have. The NV driver is built for
  size (about 730 bytes less on the ZDMS16-2, with the NV fixes) to make room.
- The dimmer chip's health report also goes out at the second round after a restart (~2 min
  later), then every 10 min as before: the first one comes seconds after a restart, and after an
  OTA update Zigbee2MQTT was still configuring the module then and dropped it (the module sent it
  and the coordinator acknowledged it, seen with a sniffer), so the hub waited 10 min.
- Attribute reports ask for an APS acknowledgement (every Telink build). The SDK sent them
  without one, so a report lost on a hop past the first (seen: an on/off report after a wall
  switch press, lost on the last of three hops) left the hub with the old state until the next
  change. The coordinator acknowledges each one; when no acknowledgement comes, the module sends
  the report again 1-2 s later, up to 3 times (a send the next hop did not take goes again at
  once; a route the module could not find gets no second try). Only reports to the coordinator
  or another single device ask; reports bound to a group do not (the stack clears it for
  groups). A report asks only while fewer than 4 of the module's frames wait for an
  acknowledgement, so a dimming move to a hub that does not answer cannot fill the stack's
  16-frame send queue (when it is full, every new frame of the module is dropped); the reports
  past them go out as before. "About 4": counted per report pass and per firmware report, and a
  report takes one entry per device it is bound to (the converter binds the coordinator alone;
  a device that answers frees its entry at once).
  A resend is the report as it was, so it could reach the hub after a newer one and bring back
  the older value (a level from the middle of a hold after the final one, "on" after a quick
  "off"): a newer report of a channel's on/off or level stops the resends of the older ones of
  that cluster. A newer report that lacks an attribute of the older one (a report carries up to
  two) stops that one's resend too: it waits for its next change, as before this change. The
  wall switch gestures keep their resends (each one is an event); the converter takes a copy or
  a late one (within 10 s of the last gesture: the same value, or a sequence 1..7 behind) as no
  new gesture. The firmware's own reports (MCU version and build, health record, flasher status,
  nwk_command_security) are not stopped: they are of different attributes of one cluster (a late
  flasher status during a job can still come after a newer one). On end-device builds each
  acknowledgement waits at the parent until the module polls for it. The SDK's zcl_reporting.c
  is taken with a patch for it (src/telink/patch_sdk/zigbee/zcl/zcl_reporting.c.patch).
- The "secure all" check (above) also runs on routers right before the stack's first link
  status after each start (a start-up on a network, a join, a rejoin): the stack sends that link
  status before it tells the module of the join, so after a join of a module whose record had
  lost the flag the first link status still went out unsecured (seen on the bench with the
  debug builds' 0xA3), and only the next one, 15 s later, was secured. The check at the join's
  end stays. End devices send no link status: their check is the one at the join's end, as
  before. The link statuses every 15 s are sent inside the stack and not checked, so a flag lost
  while on the network stays lost until the next start, as before.
- The NWK frame counter's periodic save is the module's own (every Telink build): twice in a row
  once the counter is 1008 above its last save, on a network with nothing under way. The stack
  saved it only when the counter was exactly on a multiple of 1024 at the end of a main loop
  pass; a pass that secures more than one frame (a frame of the module and a relayed one,
  timers' frames) could step over it and skip the save of a whole block. The SDK's load takes a
  save more than 1024 above the one before it for a bad write and goes back, so a restart (a
  power cut, the end of an OTA, a config write) or a leave after such a skip could start below
  counters already sent, and the neighbours dropped the module's frames as replays until it
  caught up. Debug builds (MCU_DUMP=1): the W4c wipes (Basic 0xff58) save the counter twice,
  empty the network NV and restart in one go, 500 ms after the write, as the stack's own leave
  does; they emptied the NV at the write and restarted 500 ms later without a save, so the
  start-up after went back to the last periodic save, below frames already sent. A restart due
  before (another write's, a power cut) drops the wipe: its log record says whether it ran.
- Downlink hint, every router build, the ZDMS16-2's normal builds on the 1 MB map too (not its
  transition build: left out there for room on the 512 KB map): when an end device child's frames
  go up through the module and nothing comes back, the module tells the coordinator once that its
  route to the child is dead (a NWK Network Status, link failure 0x02, about the child, unicast to
  the coordinator), and a Z-Stack coordinator drops that route and looks for a new one. Seen: a
  router on the coordinator's route to a sleepy remote took every frame for it and dropped it
  without a word, so the remote's downlink stayed dead and it gave the coordinator up. The
  signals: the child sends a frame that asks for an APS ACK to the coordinator again and no frame
  for the child came down through the module since the try before (the ACK was lost upstream), or
  the child asks for the coordinator's address (it has given the coordinator up). Only for a live
  child (the frame came from the child itself, MAC unicast to the module, and the neighbour table
  says end device child, checked again just before the send). Bounds: per child the first at once,
  then after 1, 2, 4 ... minutes up to one an hour while it goes on, also when only some of the
  child's frames go unanswered (each hour without a signal takes one step back); at most 4 at once
  for all children, then one every 10 min; never a broadcast. RAM only (132 bytes); a restart
  starts over. Debug builds (MCU_DUMP=1): Basic 0xff62 makes the module a black hole for one
  address, or sends one hint at once, for the bench ([debugging.md](contribute/debugging.md)).
- TS110E: `start_boost_level` and `start_boost_fade` (lightingBallastCfg 0xff13 / 0xff14 of the
  dimmer endpoints; the virtual MCU's DPs 182..185, NV item 73): the start boost from dark goes
  to that share of the output from `min_level` to `max_level`, whatever the curve (1..100 %,
  default 100: `max_level`, as before), and then fades down to the level in that time instead
  of jumping there (0..1 s in steps of 0.05 s, default 0: at once, as before), so a lamp that
  needs the kick no longer flashes full first. A hold from dark reports its minimum through the
  boost and its fade; a lit hold that begins in the fade starts where the boost goes. A unit
  paired before shows them after a Reconfigure (a build before them refuses the read). Not on
  the ZDMS16-2: its boost is Open Dimmer's, which has no such setting yet.
- A remote's hold like the wall switch's, in the ZDMS16-2's normal builds on the 1 MB map and in
  the TS110E's builds: `remote_hold_like_wall_switch` per channel (bit 0 of Level Control 0xff13, NV items 74..77; off
  by default). On, a Move or Move with On/Off from the network (the hold of a remote or a switch
  bound to the channel) goes the way the module picks, as Open Dimmer picks its wall switch
  hold's: a Move with On/Off from off comes on at the minimum and goes up; at or near the minimum
  (within 2 levels) up, at or near the maximum down; within 2 s of the end of the last such hold
  the other way; else towards the far end (without Open Dimmer's learnt ways per level band).
  Down it stops at the minimum and the light stays on, where ZCL's Move with On/Off turns it off.
  The release (Stop) ends it and the rate is the sender's, as before. A Move without On/Off while
  the light is off (ExecuteIfOff) is no hold: it moves the level the light comes on at, the
  sender's way. A Move that comes again within 0.5 s of a hold's start, before its Stop (a switch
  bound to the light and to a group of it sends each command twice), keeps that hold's way; a
  later one is the next hold after a lost Stop and goes the other way. For a switch with one
  button for both ways, whose holds only alternate up and down (this firmware's own switches do,
  starting up): its hold no longer goes up first from a bright light, and a hold down no longer
  turns the light off. Leave it off for a remote with separate up and down buttons: it needs the
  sender's way. The module does it with any MCU. Zigbee2MQTT shows it on the ZDMS16-2 with the
  Open Dimmer settings (Open Dimmer 2.2 or later, or `open_dimmer_settings: show`) and on the
  TS110E always, and configure reads it (a unit configured before: after a Reconfigure); a build
  without it (the ZDMS16-2's on the 512 KB map or its transition, a TS110E build before this
  one) refuses the read and the write. A unit that comes through the transition, or a TS110E
  updated from an earlier build, has it off: the NV stays as it is, and no build before writes
  those items.
- A remote's double tap to full, in the same builds: `remote_double_tap` per channel (bit 1 of the
  same Level Control 0xff13, BITMAP8, and the same NV items 74..77; off by default: a Toggle acts
  at once, as before). One attribute for both settings: the debug normal build's attribute table is
  full (128 of 128). Zigbee2MQTT shows them as two settings; a write of one reads the attribute
  first and keeps the other bit (no answer to that read: nothing written). On, for a Toggle from
  the network (a switch that sends one per tap, such as this firmware's in the momentary mode with
  `action_mode` toggle_simple, the default: at the release with `binded_mode` short_press or at the
  press with press_start): a Toggle that would switch the light off waits 500 ms; a second Toggle
  in that window takes the light to full (MoveToLevelWithOnOff 254 in 0.4 s, as the wall switch's
  double tap goes there for its bound lights) and the off never happens; without one the off comes
  at the window's end, as the Toggle would have done it. A Toggle that switches the light on acts
  at once, and a second one within 500 ms takes it to full instead of off. After a double tap the
  next Toggle starts again (a third tap is a first one). On, Off and the level commands are not
  delayed; one of them in the window drops a waiting off, and any off of the light (the wall
  switch's, a countdown's, a Move's at the bottom) or, with Open Dimmer, a wall switch gesture in
  the normal mode ends the window (in the detached mode the gestures are left alone: they may be
  the very Toggles of a binding to the light; the TS110E's wall switch gestures count as Open
  Dimmer's). Stop does not end it, and with the ZDMS16-2's factory MCU a wall switch hold does
  not either (only its off). An On or a level command leaves the window of a
  Toggle's on open (it still ends 500 ms after the Toggle), so a hub that adapts the light as it
  comes on (such as Adaptive Lighting) does not turn a double tap from off into an on and an off
  0.5 s after the second tap. 500 ms: Open Dimmer's own tap gap is 400 ms, plus the radio's and
  the switch's timing. With it on, every Toggle that switches the light off acts 0.5 s later,
  also a toggle from Home Assistant or Zigbee2MQTT. A write drops any bit above the two; a stored
  value with one is no value of this build's: both off.
- TS110E: both settings above (`remote_hold_like_wall_switch`, `remote_double_tap`) are in its
  build too, on both channels, with its own fades in the frames to the dimming MCU (the double
  tap's full in 0.4 s, a waiting off's fade-out at the window's end). Its attribute table is at
  114 of 128 with them, and the image is 756 bytes larger (about 12 KB of the 512 KB map's slot
  left). The stub's every-feature build, which has the virtual MCU and the carried MCU image
  together as no board has, leaves the attribute off the virtual MCU's channels: the TS110E's
  config would count 129 attributes of 128 there. Tests: tests/test_hk_remote.py on a stub built
  with the TS110E's flags.
- Zigbee2MQTT: `level_move_rate` (a switch's) says levels per second; it said steps per ms.
- Docs: the conversion steps ([updating.md](updating.md#conversion), [ts110e.md](ts110e.md))
  warn about Tuya's boot loader: a power cut during the copy it makes right after the transfer
  of a conversion can make it write over the module's whole 1 MB flash, its identity,
  calibration and keys too. Keep the power on until the module is back.
- The version is 1.2.0 (was 1.1.3). Bench builds of the 1 MB map with 1.1.3 file versions (up
  to 0x11033125) are on modules, and a module is offered only a higher file version: every build
  from here on is 0x1200xxxx. A test fails for a tree that has a 1 MB map board and a lower
  VERSION (a merge that takes the version from elsewhere).
- `-from_tuya` files are checked against the factory firmware's real staging address too: the
  ZDMS16-2's and the TS110E's factory firmware stores the conversion image at 0x70000, not at
  the SDK's default 0x77000 that the check knew. No byte of the image may read as an NV sector
  header where the conversion leaves it; the images built so far pass at both.
- The Telink builds take the Basic cluster's date code from the build (`BUILD_DATE=YYYYMMDD`,
  today by default) as one constant read at run time. From the compiler's `__DATE__` the digits
  were folded into the code: its size changed with the day and moved
  everything linked after it, so an image rebuilt on another day was not the image that was
  tested. Now two builds of one commit differ in the 8 date bytes only.
- Tests only (no change in the image):
  - `test_nv_migrate.py`: the conversion from the factory firmware with the normal 1 MB build
    as one chain on one flash (fresh map, the take of the factory network, second start-up).
  - `test_dimmer_follow.py`'s helper `setup()` is `set_follow()`: pytest 7 called a module's
    `setup` as its nose-style module hook (12 errors in the release chain, whose runner has
    pytest 7).
  - `make tests PYTEST_ARGS="-n 4 --dist loadfile"` runs the suite with pytest-xdist: each
    worker runs in a directory of its own under `.xdist/` (the stub's NV data and the build
    paths are relative to it).
  - A stub that a test left running is stopped after the test (stubs of module or session
    fixtures are kept): they piled up to hundreds of processes in one full run and slowed the
    rest of it down.
  - The virtual MCU's gesture tests read the gesture attribute before the press or release
    (`press_g`, `release_g` in `test_hk_dimmer_od_features.py`): the stub runs on between two
    commands, and on a loaded machine a gesture reported at once was out before the test's
    first read (one failure in a full run with four workers; the firmware was right).
  - The stub's frozen clock (`--freeze-time`) starts at 0. Its start and its first read were two
    looks at the real time, so now and then (more often on a loaded machine) a start-up kept
    1 ms where another run kept 0, and the attribute listings that `test_dimmer_only.py`
    compares differed in the dimmer chip link's start-up time (one failure in a full run).
- The fork's builds include the TS110E (ZH-Z06, `_TZ3210_3mpwqzuu`) from this build on: its
  update and its conversion from the factory firmware (`-from_tuya`) are in the build branch's
  index, and each build's files are a release `ts110e-3mpwqzuu-<build>`
  ([ts110e.md](ts110e.md#converting-from-the-stock-firmware)).
- **UNTESTED boards, at your own risk** (no unit of these names has been converted yet). What to
  check first:
  [open-dimmer docs/other-boards.md](https://github.com/patapovich/open-dimmer/blob/main/docs/other-boards.md).
  - **AVATTO ZDMS16-1** (1 channel): `_TZE284_nqqylykc`, `_TZE204_nqqylykc`, `_TZE204_5cuocqty`,
    `_TZE204_huu3td85`, `_TZE284_huu3td85`, `_TZE204_2cyb66xl`. One image for all
    (`MODULE_AVATTO_ZDMS16_1`: `DM1`, model `TS0601-ZDMS16-1`, image type 47131; the other five
    boards are its aliases, `build: no`), with Open Dimmer carried as on the ZDMS16-2 and the
    channel 1 settings. On the 1 MB flash map from its first build, with everything the
    ZDMS16-2's 1 MB builds have (the remote hold like the wall switch and the remote double tap
    too, on its one channel): no unit runs a 512 KB-map build, so there is no transition
    build, and a stock module takes the build's `-from_tuya` file. The converter's stock
    ZDMS16-1 definition gets OTA for these names only, and the OTA index offers them the
    conversion. Not `_TZE204_tgdnh7pw` (a US wall dimmer with buttons that zigbee-herdsman-converters
    lists as a ZDMS16-1) and not `_TZE28C1000000_*` (another Tuya stack).
    Why it may work: the ZTU runs Tuya's generic `TL_common_link` firmware (the stock
    `_TZE284_jtbgusdc` ZTU app is byte for byte `TL_common_link` 1.0.14), so a ZDMS16-1 on
    `appVersion` 74 / 78 (seen for `nqqylykc` and `5cuocqty`) very likely has the same stock OTA
    client as the converted ZDMS16-2 units. Not known: its dimming MCU, and its Zigbee module's
    flash size. The 1 MB map needs 1 MB of flash, as every ZDMS16-2 seen so far has; on a
    512 KB module the image hangs at the start-up, and only a wired flash (SWS) brings it back.
    Home Assistant: the stock definition names no endpoint, the converted one names it `dimmer`,
    so expect new entity ids (with `_dimmer`).
  - **AVATTO ZDMS16-2** `_TZE204_fjms2pi9` and `_TZE284_fjms2pi9`: boards of their own with the
    ZDMS16-2 config: aliases (`build: no`) of the ZDMS16-2's image (type 47123, the 1 MB map),
    which a stock module takes as that build's `-from_tuya` file. No transition files for them.
  - Untested boards (device_db `untested: true`; their own type numbers 47131..47138, of which
    an image carries only that of the board it is built as, 47131) get the conversion in
    an OTA index entry of their own: the warning as release notes (Zigbee2MQTT 2.8 or newer shows
    it in the update dialog; older versions only log it, Home Assistant never shows it), and
    `minFileVersion` / `maxFileVersion` from `stock_min_file_version` / `stock_max_file_version`
    (74..78: stock `TL_common_link` 1.0.10..1.0.14, the versions converted on ZDMS16-2 units), so a
    module on an older or newer stock firmware is not offered it. The tested ZDMS16-2 names keep
    their entry as it was.
  - With the converter, Zigbee2MQTT and Home Assistant show this conversion as an ordinary update
    for every module of these names in the network.
- Configure after a conversion: on a dimmer-only board with one dimmer (the ZDMS16-1) the
  re-interview check (Zigbee2MQTT may still hold the stock endpoints 1 and 242) looks at the wall
  switch's endpoint 2. The last dimmer endpoint is endpoint 1 there, which the stock module has
  too. Other boards keep the check on the last dimmer endpoint (2 on the ZDMS16-2).
- CI builds the ZDMS16-1 image next to the ZDMS16-2's, and one release carries both. Every
  board's build names its files alike, so a release with the images of more than one board (a
  `--bin-dir` per board; without them such a run is refused, as before) names each asset
  `<board>-<file name>` (e.g. `MODULE_AVATTO_ZDMS16_1-tlc_switch-1.2.0-<id>-from_tuya.zigbee`);
  the index entries point at their own board's asset (matched by sha512). The release text lists
  the files per board. A `--board-label` of a board without images stops the publish (a build
  that missed a board). The TS110E keeps its own release, and the pinned transition entries are
  left alone as before.
- The pinned transition entries (image types 47120 and 47121, the update and the forced one)
  carry release notes: step 1 of 2, what the step keeps, to check for updates again after it,
  that it is one-way, and the link to [updating.md](updating.md#avatto-zdms16-2-two-updates-to-120).
  Zigbee2MQTT 2.8 or newer shows them in the update dialog.
- The 1 MB flash map's image types are now 47123 and 47131..47138 (the compile-time check of
  `src/telink/hal/zigbee_ota.c`): a build of one of them without `FLASH_MAP=1M`, or a 1 MB-map
  build of another type, does not compile. A `flash_map: 1M` board may have no
  `transition_image_types` (a board on the 1 MB map from its first build).

- **Experimental OTA index** (`zigbee2mqtt/ota/index_router-EXPERIMENTAL.json` on the build
  branch): the default index plus the conversion for three TS110E names that look like the tested
  `_TZ3210_3mpwqzuu` board but have never been converted or opened: `_TZ3210_tkkb1ym8` (QA QADZ2),
  `_TZ3210_jl1jvahv` (EKF Connect sdsh-2g-zb) and `_TZ3210_wdexaypg`. The same image, offered only
  to the stock version seen for each name (64, 64 and 65), with a warning as release notes. The
  default index never lists them: nothing read over Zigbee proves a board, and other TS110E boards
  ask for the same update. What is known, what to check first:
  [ts110e.md](ts110e.md#other-names-experimental).
  - device_db: `experimental: true` (with `untested`) on alias boards of the TS110E; no image and
    no converted definition of their own (converted, they report the TS110E's names).
  - The converter gives their stock definitions OTA (`QADZ2`, `TS110E_2gang_1`; `_TZ3210_jl1jvahv`
    has none in zigbee-herdsman-converters and gets the `TS110E_2gang_2` one).
  - `make tools/experimental_ota_index` (helper_scripts/make_z2m_ota_index.py --experimental)
    writes the index from the default one, after its links are final.

- **One-channel TS110E names, experimental** (the experimental index only): `_TZ3210_k1msuvg6`
  (OXT / GIRIER), `_TZ3210_cyuyd5az` (EKF Connect sdsh-1g-zb) and `_TZ3210_zxbtub8r` (Lonsonho /
  GIRIER) get an image of their own, the TS110E firmware with the first channel only (image type
  47124, converted model `TS110E-HK-1CH`). **It has never run on a unit**: no one-channel unit
  has been opened or converted. The level frame is the one documented for the Wi-Fi one-channel
  sibling; the pins (S1 B4, button C3, LED C2) follow from that sibling's pin map; the dimming
  MCU's range command with one channel is a guess (mask 01, sent in two forms). A wrong switch
  pin can be corrected in `device_config` after the conversion. What is known and what is not:
  [ts110e.md](ts110e.md#one-channel-names-experimental).
  - `hk_dimmer.c`: `HK_ONE_CHANNEL` (device_db `hk_channels: 1`, board.mk `HK_CHANNELS`): the
    first channel only, with its NV, DPs and attributes where a two-channel board has them; the
    second channel's DPs get no answer and its attributes are not in the tables; the token is
    `HK<s1><button><led>`. One light endpoint (1), one wall switch endpoint (2). The images of
    the tested boards do not change: built before and after with one fixed version, the TS110E's
    and the ZDMS16-2's and ZDMS16-1's `.bin` are byte for byte the same.
  - OTA index: an experimental board with an image of its own. Its `-from_tuya` entry stays in
    the default index with the converted module's name alone (no stock module has it); the
    experimental index adds it for the three stock names (64, 64, 65) with a warning of its own.
  - Converter: a definition for `TS110E-HK-1CH` (one light, no `follow`, a three-pin `HK` token
    in `device_config`); the stock `TS110E_1gang_1` / `TS110E_1gang_2` definitions get OTA for
    these three names only.

- **TS110E "klt" names, experimental** (the experimental index only): `_TZ3210_pagajpog`
  (Lonsonho QS-Zigbee-D02-TRIAC-2C-LN, two channels) and `_TZ3210_ngqk6jia` (Lonsonho
  QS-Zigbee-D02-TRIAC-LN_1, one channel) get an image each (image types 47125 and 47126, converted
  models `TS110E-KLT-2CH` and `TS110E-KLT-1CH`). **Neither has run on a unit**, and no unit has
  been opened. Their pins (S1 B5, S2 B4, button C2, LED C3) and level frames are read from the
  two names' public stock images, not guessed; the dimming MCU itself has not been seen. What is
  known and what is not: [ts110e.md](ts110e.md#klt-names-experimental).
  - `hk_dimmer.c`: `HK_KLT` (device_db `hk_frame: klt`, board.mk `HK_FRAME`): the bare level
    frame the stock firmware sends (`FF 55 <ch> <L1> <L2> <ramp> 0A`; with `HK_ONE_CHANNEL`
    `FF 55 <L> <ramp> 0A`), no range command, and `momentary` as the wall inputs' default. The
    codes that MCU sends to the module are not read. The other images do not change: built
    before and after with one fixed version, the TS110E's, its one-channel image's and the
    ZDMS16-2's and ZDMS16-1's `.bin` are byte for byte the same.
  - OTA index: both images' `-from_tuya` entries stay in the default index with the converted
    names alone; the experimental index adds them for the stock names (65..69 and 66..70) with
    a warning of their own.
  - Converter: definitions for `TS110E-KLT-2CH` and `TS110E-KLT-1CH`; the stock `TS110E_2gang_2`
    and `TS110E_1gang_2` definitions get OTA for these two names too.

## 1.1.3-d903f5ea (2026-11-24), carries Open Dimmer 2.2.8

- Carries Open Dimmer 2.2.8.
- The `_TZE204_o9gyszw2` variant of the AVATTO ZDMS16-2 is a board of its own
  (`MODULE_AVATTO_ZDMS16_2_O9GYSZW2`, the same firmware as the other two): the converter's stock
  definition gets OTA for it and the OTA index offers it the conversion, so the fork's converter
  alone converts it (tested on one unit, which needed a temporary converter before). Its factory
  MCU is not read-protected; the SWD install of this build takes it (below).
- OTA index: an image is also offered to the stock names of the boards with the same
  `config_str` (the same image). CI builds the ZDMS16-2 board only, so its conversion entry
  listed `_TZE284_jtbgusdc` alone and Zigbee2MQTT never offered the conversion to a stock
  `_TZE204_jtbgusdc` or `_TZE204_o9gyszw2` module, though the converter gave them OTA.
- A wall switch on within 5 s of the dimmer's own off (tapped off and on again) brings the light
  back at the level it had: no OnLevel then, so an automation's night level kept in OnLevel no
  longer replaces a level set by hand a moment before. After an off from the network the OnLevel
  as before.
- Open Dimmer 2.2.8: `fade_off_slow_zone` and `hold_slow_zone` are a share of the channel's
  min..max (before: of the whole scale); the labels say so. Defaults 15 / 25 %.
- `multi_press_reset_count` works on the ZDMS16-2 with Open Dimmer 2.2.8: the dimmer chip counts
  the closures of one wall switch (each within 10 s of the first, as the factory MCU does with its
  fixed 8) and asks for the leave and pairing at that count; the module writes the count to it
  (DP 181) whenever the dimmer chip's dump says another (it is not saved there: 8 at its every
  start) and at every write of the setting. 0 turns it off; 1..7 act as 8. A factory MCU keeps
  its own 8.
- A module converted from the factory Zigbee firmware keeps its network: the conversion moves
  only the image, and the factory NV (Tuya's 1 MB layout, at 0xD8000) is still there while this
  firmware's NV is at the 512 KB layout, so the module came up factory new and joined again only
  while joining was allowed (a Permit join after the conversion's power cycle). Now, when this
  firmware's NV has no network information and the factory NV has an intact one (byte sum or CRC
  checked, the structure sizes this SDK has), its network information, security material and
  trust centre link key are taken before the stack starts; the factory network information is
  then erased, so a factory reset later never brings it back.

- A factory dimmer chip that answers the module's "not connected" with a leave and pairing
  request no longer resets the module: after a restart the module tells the chip "not
  connected" until its network is back, and a request that comes within 3 s of that, once the
  network is back, is refused (the chip is told the module is connected). The module button
  resets as before.
- Release builds carry no debug parts: the MCU link diagnostics (the event log and the Basic
  attributes 0xff40..0xff45 and 0xff4f, read by helper_scripts/decode_mcu_diag.py) are built
  only with `make MCU_DUMP=1`; the counters the MCU update and the SWD master use stay.
- The module keeps its factory identity over the conversion: the manufacturer name of its
  factory Zigbee firmware (from the factory NV, Tuya's module 10, e.g. `_TZE284_jtbgusdc`; also
  on modules converted before this build, while their factory NV is there) and the version of
  the factory dimmer chip as the module first heard it (before Open Dimmer replaced it). Kept
  in this firmware's NV, shown as Basic 0xff59 (character string, "_TZE284_jtbgusdc, MCU
  1.0.7") and in Zigbee2MQTT as the diagnostic `factory_identity`, read at configure.

- The SWD job `install` (and the automatic install of the first start-up with the wires) takes
  any factory dimmer chip, whatever its firmware: also one that left its flash open (read
  protection level 0, seen on a `_TZE204_o9gyszw2`). There no protection change erases the
  flash, so the install erases its pages itself (page by page, the hidden 12 KB too; kept over a
  power cut like the steps past the option bytes), then writes the option bytes and the
  bootloader as for a read-protected chip. A chip with Open Dimmer's bootloader or app is never
  taken for a factory one; a write-protected sector refuses it before anything is erased. The
  install no longer needs a factory version on the UART (it refuses only a chip that told an
  Open Dimmer version), and the chip is identified by its debug port, AP, CPUID and IDCODE: the
  ROM's CRC is told, not checked (ROM revisions differ: 0xA52232EA, 0x62889B8E seen).
- SWD job `dump` (control 6, debug builds only: `make MCU_DUMP=1`): reads a dimmer chip at read protection level 0 over Zigbee, without
  writing it: a factory chip that left its flash open (seen on a `_TZE204_o9gyszw2`) or one
  running Open Dimmer. It attaches at once or, when the factory firmware holds the SWD pins, at
  the next power-up (armed like `install`); the core is halted, the CRC-32 of the 32 KB flash
  (the hidden 12 KB included) goes to `sector0_crc`, and then each write of the dump address
  (Basic 0xff53, uint32) fills the dump data (0xff54: the address and the 44 bytes there; flash
  0x08000000..0x08007FFF, system memory 0x1FFF0000..0x1FFF0FFF). The abort job, or 10 minutes
  without a read, ends it with a reset of the chip, so its own firmware starts again. A
  read-protected chip is refused; reading its protection has already closed its flash to the
  running core, so it is held halted with the gate outputs low until the next power cycle.

- Carries Open Dimmer's bootloader v3 for the SWD job `update_bootloader`: images up to 26 KB,
  their part past 14 KB in the dimmer chip's hidden flash (open-dimmer docs/BOOTLOADER.md
  section 18). The carried image may now be up to 26 KB (`IMAGE_MAX`); a chip under bootloader
  v2 declines an image over 14 KB and keeps its app.
- Open Dimmer 2.2.8's wall switch options per channel, from its DP 180 (both channels' bits):
  `long_press_from_off` (genOnOffSwitchCfg 0xff15, on by default; off, a long press from off
  brings the light on at its level and the hold goes on from there instead of rising from the
  minimum) and `double_tap_full` (0xff16, on by default: two short taps take the light to its
  maximum). Shown and written only for an MCU that has them (its dump tells); a write changes
  its own bit only.
- Open Dimmer 2.2.8's custom dimming curve per channel: `dimming_curve` `custom` and its table
  `custom_curve` (lightingBallastCfg 0xff12, 17 points 0..10000): passed on to the dimmer chip
  (DPs 174..179), which saves it, and shown as the chip reports it; made for a lamp by
  open-dimmer's `tools/custom_curve.py`.
- Open Dimmer 2.2.8's lamp compensation per channel (lightingBallastCfg 0xff11, in levels
  0..63, DP 172 / 173; Zigbee2MQTT `lamp_compensation`): for LED lamps that are brighter
  dimmed down than switched on at the same level. Shown and written only for an MCU that has
  it (its dump tells; any other one: none, a write sends nothing).

- The dimmer chip's health report reaches the hub seconds after a restart of the module or of
  the chip (Open Dimmer 2.2.7 sends it 3 s after the two made contact; it came up to 2 min
  after the module's start). A report made while the module is not on a network is not
  counted as the one sent.

## 1.1.3-d983b68a (2026-11-21), carries Open Dimmer 2.2.6

- A wall switch hold with Open Dimmer is followed from its hold gesture to its release: a level
  command that arrives during the hold (a hub's periodic brightness update) no longer holds
  the hold's level back for 3 s, a Move command stops for the hold, and lights bound to the
  switch end at the level the hold ended at.
- Stop stops a transition (a level command with a time) where the light is, and a Move or
  Step during one starts from there instead of from the transition's end (Open Dimmer 2.1.14
  or newer; lit-to-lit transitions).
- A wall switch on, or a MoveWithOnOff up from off, right after a command with a transition
  time no longer runs in that command's time.
- An auto-off countdown survives a restart of the dimmer chip (its update, a watchdog reset):
  the rest of the time is written again, or the light goes off if the time has passed.
- Open Dimmer updates: the wait after the light went off is 70 s (was a minute; a transition
  to off can take 65.5 s) and it also runs from the module's start when the light is off then.
  An update is offered only to a running Open Dimmer, not while the chip sits in its
  bootloader.
- The dimmer chip's health report (uptime, reset cause, temperature) is sent to the hub at
  the first round after the chip restarted alone (an update, a watchdog reset), then every
  10 min as before. It could wait up to 10 min for its turn.
- Two-wire install: `abort` after the read protection was removed keeps the install armed
  while the dimmer chip is silent (status error 16; it goes on at the next power-up, and
  abort drops it once the chip answers), and `install` is refused while such an install waits.
  An install taken up after a power cut during the option bytes keeps its relaxed checks over
  three more power-ups. An install taken up later identifies the chip before it writes, and
  ends at once when the bootloader is already in place.

## 1.1.3-09a180fa (2026-11-20), carries Open Dimmer 2.2.6

- Open Dimmer updates wait for the light to be off: the MCU's bootloader keeps the light dark
  for the few seconds it writes, so an update while the light was on made it go off and on
  again. The update now goes a minute after the light was switched off (at once if it was off
  already), a day later at the latest.

## 1.1.3-8ea2f5f2 (2026-11-20), carries Open Dimmer 2.2.6

- Carries Open Dimmer 2.2.6.
- Every build's OTA images are also the assets of its own release (tag
  `zdms16-2-<build>`), and the index files point there: GitHub counts those downloads. Same
  files and sha512, same index address.

## 1.1.3-2b74dd50 (2026-11-20), carries Open Dimmer 2.2.5

- No "off" at a restart: after an update (or any restart) the stack reported the dimmer's
  defaults (off, level 0) before the MCU had told the light's state, and a hub took that as the
  light going off (Adaptive Lighting then dropped a level set by hand). The reports now wait
  until every dimmer knows its state (10 s at most).

## 1.1.3-69efbba2 (2026-11-20), carries Open Dimmer 2.2.5

- Carries Open Dimmer 2.2.5.

## 1.1.3-aa9ab5d4 (2026-11-20), carries Open Dimmer 2.2.4

- A wall switch hold from dark is followed in real time: the module ends its 3 s level holdoff
  (taken after writing the wall switch's OnLevel) when Open Dimmer reports the hold, so the
  hub and the bound lights get the hold's level every 0.5 s instead of the OnLevel during the
  hold and the real level about 2 s after the release.

## 1.1.3-796e77e9 (2026-11-20), carries Open Dimmer 2.2.4

- Rebuilt, nothing new; carries Open Dimmer 2.2.4.

## 1.1.3-c47efc61 (2026-11-20), carries Open Dimmer 2.2.4

- The two-wire install is on by default: a module whose stored config has no SWD token (written
  before the board default had it, e.g. by hand) gets the board's `SWD3D7;` once with this
  update. Soldering the two wires then installs Open Dimmer at the next power-up; a module
  without the wires only reads one pin at start-up. A token removed by hand later stays removed.
- Every change of home-dimmer gets its module firmware built (the OTA images on
  home-dimmer_build), not only a new Open Dimmer release.

## 1.1.3-8bf3a03c (2026-11-20), carries Open Dimmer 2.2.4

- Scenes are forgotten when the module leaves its network (group 0's too, which no group
  removal drops): a module paired again no longer recalls what the old network stored.
- `brightness_fade_time` shows 2 (s) when unset instead of nothing ("unknown" in Home
  Assistant), and a written 2 is stored as unset: the module's default is the whole range in
  2 s; the preset default sets it.

## 1.1.3-3a64905e (2026-11-20), carries Open Dimmer 2.2.4

- The module firmware is built for size (its own code; the Zigbee SDK as before): about 5 KB
  more room in the OTA image for later features. A build check refuses a switch the Telink
  compiler would turn into a wrong jump (it made the Scenes commands restart the module).
- MCU link diagnostics: a factory MCU's late answer to a brightness write (it answers after its
  fade, ~1 s) is no longer logged as an ACK timeout.

## 1.1.3-a1b1d4ec (2026-11-20), carries Open Dimmer 2.2.4

- Rebuilt, nothing new; carries Open Dimmer 2.2.4.

## 1.1.3-2973d678 (2026-11-20), carries Open Dimmer 2.2.4

- Rebuilt, nothing new; carries Open Dimmer 2.2.4.

## 1.1.3-b9e411c1 (2026-11-20), carries Open Dimmer 2.2.4

- Carries Open Dimmer 2.2.4.

## 1.1.3-ee5a9c9f (2026-11-20), carries Open Dimmer 2.2.3

- Open Dimmer without a probe: solder two wires from the module's free pads D3 and D7 to the
  MCU's SWD pads (CN2 SWC and SWD), power the module on, and it installs Open Dimmer by itself
  (a factory MCU: read protection removed, which erases it; the bootloader written; the app
  sent over the UART; Open Dimmer's default settings). The SWD master is on by default
  (`SWD3D7` in the board's config); without the wires it reads one pin per start-up and nothing
  else. It installs once, at the first start-up that sees the wires; an MCU that runs Open
  Dimmer already is left alone. The wires need no resistors: the module drives SWDIO
  open-drain and SWCLK only after finding it free. With the device option `mcu_flasher: show`, `mcu_flasher_status` tells what it
  did, and `mcu_flasher` starts the manual jobs: `survey_dp`, `survey_full` (identity, option
  bytes, checksums, app header; read only), `update_bootloader` / `update_bootloader_force`
  and `install` (writing jobs: the job's name into `mcu_flasher_confirm` first), `abort`.
  Wires soldered before the conversion: the factory MCU holds its SWD pins until the module
  is power-cycled; `mcu_flasher_status` is not needed to see it, `mcu_firmware` then says
  "Tuya (stock): power-cycle the module to install Open Dimmer" (also while the install runs
  or after it failed), and configure binds the Basic cluster for the SWD master's reports.
- Z2M converter: the stock module's definition (AVATTO ZDMS16-2, the `_TZE284_jtbgusdc` and
  `_TZE204_jtbgusdc` manufacturer names only) is in `switch_custom.js` with OTA, so the conversion
  is offered with this one converter file (`tuya_with_ota.js` is not needed for it). Configure
  interviews a converted module first when Zigbee2MQTT still has the stock firmware's endpoints
  (1 and 242): its interview right after the OTA can answer from its database before the module
  is back, and the reconfigure then failed on the missing endpoint 2.
- Green Power is left out of the ZDMS16-2 build (`src/telink/patch_sdk/gp_stub.c`): this
  firmware never starts it, so a GP frame never got past the stack; now the frame is dropped at
  once. The OTA image is 6.2 KB smaller (room for the SWD master and Scenes). The OTA files are
  now linked with the board's own flags (they were linked again without `DIMMER_ONLY`), and the
  OTA step runs the symbol checks on that link.
- The OTA server's side is left out of the ZDMS16-2 build (the module only ever receives
  images): the SDK's `ota.c` and `zcl_ota.c` are compiled through
  `src/telink/patch_sdk/ota_client_only.c` and `zcl_ota_client_only.c`, with the SDK's flags.
  A client-to-server OTA command (which only a server receives) is answered as unsupported.
  The OTA image is 2.3 KB smaller.
- Zigbee Scenes on both channels (genScenes: Zigbee2MQTT's `scene_store`, `scene_add`,
  `scene_recall`, `scene_remove`, also for groups). A scene keeps the channel's on/off state and
  brightness; a recall fades in the scene's transition time, or with the channel's fade
  settings when the scene has none (a stored scene, one added without a transition). 16 scenes
  for the module, kept over power cuts; a group's scenes go when the channel leaves the group.
  Zigbee2MQTT lists the Scenes cluster after a re-interview of the device. Other boards: no
  change.
- Direct control from the wall switch: each channel's wall switch has an endpoint of its own
  (3 and 4, Dimmer Switch with On/Off and Level Control clients); lights or groups bound to it
  in Zigbee2MQTT (Bind, source endpoint 3 / 4) follow it without the coordinator. Normal wall
  switch mode: its on and off go out as On / Off, and a hold dims the bound lights along with
  it: one move in the hold's direction at its measured speed (the module reports the level
  every 0.5 s through a hold; Open Dimmer from 2.2.4), then a stop and a move to the level
  the hold ended at. Detached mode (Open Dimmer): a press
  toggles, a hold dims (up and down by turns, at DefaultMoveRate or 50 levels/s), a double
  press sets full brightness. On, off, toggle and move-to-level are sent with an APS
  acknowledgement, so a bound light that misses one gets it again; groups are sent without
  one. Nothing is sent without a binding; the light entities stay as they were.
- Settings for that, per channel (Open Dimmer settings in Zigbee2MQTT): `bind_mode` auto (as
  above, by the wall switch mode), off, mirror (only following the wall switch) or remote (only
  its gestures, also in the normal mode where the channel acts too); `double_press_action` and
  `triple_press_action`: none, full, off, or scene_1 / scene_2 = Recall Scene 1 / 2 of the
  group the wall switch's Scenes binding goes to (store the scene with Zigbee2MQTT's
  scene_store). Defaults: auto, full, none. The wall switch endpoints also have a Scenes client
  for that binding.

## 1.1.3-ab06b9a0 (2026-11-19), carries Open Dimmer 2.2.3

- Conversion from the stock firmware: the outgoing NWK frame counter starts at 0x10000000 once
  (it lived in flash at a much lower value). Routers still on stock Tuya firmware remembered
  the counter the stock firmware had reached, including the thousands of frames of the
  conversion OTA itself, and dropped the module's frames as replays until it caught up
  (romasku/tuya-zigbee-switch#255, upstream PR #557). A module converted before keeps its
  counter if it is already higher.

## 1.1.3-781f0ced (2026-11-19), carries Open Dimmer 2.2.3

- Rebuilt, nothing new; carries Open Dimmer 2.2.3.

## 1.1.3-b8057066 (2026-11-19), carries Open Dimmer 2.2.3

- Carries Open Dimmer 2.2.3.

## 1.1.3-e45f44da (2026-11-19), carries Open Dimmer 2.2.2

- Z2M converter: the channels are `l1` / `l2` (were `dimmer_left` / `dimmer_right`), as the
  stock definition of zigbee-herdsman-converters names them; `mcu_version`,
  `multi_press_reset_count`, `device_config` and `device_config_ext` are on the device, not on
  the first channel. Home Assistant gets new entities for them (unique ids change): rename the
  old entities to the new ids first to keep their history.
- Open Dimmer times in seconds (`fade_on_time`, `fade_off_time`, `hold_time`, `start_boost`;
  the module keeps ms); `soft_dim_end` / `hold_dim_end` are `fade_off_slow_zone` /
  `hold_slow_zone`; labels say what a setting is (Wall switch type / mode / fast press, On
  level (wall switch), Power-on level); `on_level` has a preset previous (255);
  `mcu_temperature_calibration` is no longer shown.
- The module's rescue paths (crash loop, button window, power-on check) can install Open
  Dimmer images over 12 KB again: a bootloader run of the MCU (power-on or link probe, rescue,
  button) over an app whose settings are already in the upper place (RING_HIGH, 2.1.14 and
  later) gets the image without waiting for the app's health report. So such a unit also gets
  a newer image at the power-on check, without the ~60 s wait. Offers to the app still wait
  for the report.

## 1.1.3-6598b921 (2026-11-19), carries Open Dimmer 2.2.2

- A plain on (no brightness) is always the module's own on (`fade_on_time`, the level it
  kept), also with the Z2M option `transition` set or after an off with a transition; the
  option times brightness changes and off. Factory MCUs get on and no level for it, as before.
- No transition while the MCU version is not known yet (just paired): the module's fade, not
  at once (Open Dimmer jumped until the version was read).
- `brightness_fade_time`: a change during a running fade (a slider drag) is timed from where
  the light is, not from the last target, so the speed stays even.

## 1.1.3-bf2e8f2b (2026-11-19), carries Open Dimmer 2.2.2

- Transitions (Open Dimmer 2.1.14 and later): transition 0 is instant; without a transition the
  module's own fade; the Z2M device option `transition` (e.g. 1.2) sets a default.
- `brightness_fade_time` per channel: the fade of brightness changes while the light is on, as
  the time for the whole range (a smaller change is quicker); empty: the module's 2 s.

## 1.1.3-888bbad4 (2026-11-19), carries Open Dimmer 2.2.2

- Carries Open Dimmer 2.2.2.

## 1.1.3-d15ab6b1 (2026-11-19), carries Open Dimmer 2.2.1

- Carries Open Dimmer 2.2.1.
- The light comes on at once again after a power cut (Open Dimmer on the v2 bootloader): while
  the module carries an image it may not send yet, the bootloader's start-up check now gets an
  answer that there is nothing new, instead of no answer and a 3 s wait.
- Zigbee2MQTT learns a new Open Dimmer version after an update of the dimming MCU alone: the
  module's version report reaches it for every Open Dimmer (Reconfigure once). Modules with the
  factory MCU: no change.

## 1.1.3-f596756a (2026-11-19), carries Open Dimmer 2.2.0

- Wall switch actions (single, double, hold, ...) reach Zigbee2MQTT again: the builds
  1.1.3-5bb263e7 and 1.1.3-522e1825 left the gesture cluster out.
- After a restart of the dimming MCU an identify still running is reported as ended, like the
  countdown; an impossible countdown from the MCU is taken as a day at most.
- An Open Dimmer update that starts over is seen as such also during the pause after a failed
  one.

## 1.1.3-522e1825 (2026-11-19), carries Open Dimmer 2.2.0

- Carries Open Dimmer 2.2.0.
- Open Dimmer 2.2.0 settings (shown in Zigbee2MQTT for Open Dimmer 2.2 and later only; a module
  with the factory MCU keeps its entities as they were): `countdown` (auto-off, also ZCL
  OnWithTimedOff: the longer time wins), `switch_mode` (normal / detached / off), `fast_press`
  (in the detached mode a press is the action `press` at once), `current_level_startup`
  (brightness after a power cut), `start_boost` (for LED drivers that need a kick), `identify`.
- Health of the dimming MCU as diagnostic sensors (Open Dimmer 2.2): uptime, reset cause,
  zero-cross and UART losses, temperature, its sensor's calibration, whether its settings have
  moved.
- `execute_if_off` per channel: a brightness change while off sets the brightness the light comes
  on at (the factory MCU too: the module keeps it). `on_level_local`: the wall switch's own on
  level, apart from `on_level` (Open Dimmer 2.2). Both shown for Open Dimmer 2.2.
- Dimming by a held button (ZCL Move) follows the remote's rate; Open Dimmer moves smoothly
  between the steps.
- The dimmer endpoints are Dimmable Lights (device id 0x0101).
- Ready for Open Dimmer images over 12 KB (up to 14 KB): such an image is offered and sent only to
  a module whose MCU has reported that its settings moved (2.1.14 and later).

## 1.1.3-5bb263e7 (2026-11-19), carries Open Dimmer 2.1.14

- Carries Open Dimmer 2.1.14.
- Transition time: a Zigbee transition (Home Assistant's `transition`) is honoured by Open
  Dimmer from 2.1.14 (build 400): the change takes exactly that long at one even rate, on, off
  and level alike. Older Open Dimmer versions and factory MCUs fade by their own settings, as
  before (nothing more is sent to them).
- Smaller firmware: the ZDMS16-2 build leaves out what only other boards use (switch, relay
  and cover endpoints, GPIO buttons, LEDs and battery), about 14 KB of the OTA file, so new
  features and a larger Open Dimmer image fit below the SDK's size limit. The device works as
  before; tokens of those features in a hand-written device config are ignored.

## 1.1.3-db24e888 (2026-11-19), carries Open Dimmer 2.1.13

- Carries Open Dimmer 2.1.13.
- Open Dimmer bootloader v2 support: update offers go by build number, the carried image is
  checked as the bootloader checks it, the bootloader's power-on probe, rescue and link-probe
  requests are answered and shown in the link diagnostics; the contract the bootloader relies
  on is fixed in `tuya_mcu_ota.h`.
- Factory MCUs: frames never add up to more than 23 bytes within 2 ms and none is longer than
  29 bytes; the settings dump is asked once more per start when the first one got no answer.
- Board builds check that only boards that carry an MCU image have Open Dimmer support.

## 1.1.3-ed1016b5 (2026-11-18), carries Open Dimmer 2.1.12

- Carries Open Dimmer 2.1.12; the module code is that of 1.1.3-194952ee.

## 1.1.3-194952ee (2026-11-18), carries Open Dimmer 2.1.11

- OnLevel is kept across restarts; On to a channel that is already on keeps its level.
- An on/off the MCU answers late is matched by its value, not taken for a key press.
- The MCU is asked again when its version or identity answer is lost; routers receive MCU
  bursts of up to 512 bytes; time checks no longer go wrong when the system timer wraps.
- Z2M: `mcu_firmware` (Open Dimmer / Tuya (stock)), `mcu_version` shows the version alone,
  labels "MCU version" and "MCU firmware", device option `open_dimmer_settings`.
- The build refuses an OTA file over the SDK limit (0x34000 bytes); release builds leave out
  printf (3.7 KB less flash).

## 1.1.3-c28a892e (2026-11-17), carries no Open Dimmer image

- The secondary MCU support of upstream PR #558 with the ZDMS16-2 dimmer, plus the MCU link
  diagnostics as Basic cluster attributes (fork builds only).
