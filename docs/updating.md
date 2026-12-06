*Open the **Outline** (table of contents) from the top right.*  

# Updating OTA

This page describes **converting** and **updating** supported devices **wirelessly.**

- ***Zigbee2MQTT is heavily recommended***
- *ZHA can't re-interview and update pinouts*
- *HOMEd supports only local updates and can't edit pinouts*
- *Dimmers (AVATTO ZDMS16-2 / ZDMS16-1, TS110E; this fork's builds) are made and tested with
  Zigbee2MQTT. ZHA gets most of them, and one ZDMS16-2 has been converted under ZHA by a user
  ([Dimmers under ZHA](#dimmers-under-zha)). HOMEd has no dimmer support.*

> [!CAUTION]  
> The main branch is generally safe. However, bugs in the code **can brick your device**.  
> - Recover or restore: [flashing/](./flashing/)  
> - Restoring the original FW requires a memory dump of the stock device: [`bin/_factory/`](../bin/_factory/)

- To receive custom FW updates, your ZHA / Z2M instance must have a **custom OTA index** applied.  
- To use the new features, you must **download and regularly update the quirks / converters / extensions**.  

## Conversion

**Original fw ➡ custom fw** update steps (only Telink devices):  

> [!WARNING]  
> **Dimmers (this fork's builds): untested names are offered the conversion like any other
> update.** With the fork's index and converter, Zigbee2MQTT and Home Assistant also offer the
> conversion to stock AVATTO ZDMS16-1 modules (`_TZE284_nqqylykc`, `_TZE204_nqqylykc`,
> `_TZE204_5cuocqty`, `_TZE204_huu3td85`, `_TZE284_huu3td85`, `_TZE204_2cyb66xl`) and to the
> ZDMS16-2 names `_TZE204_fjms2pi9` / `_TZE284_fjms2pi9` (stock `appVersion` 74..78). No unit of
> these names has been converted, and the conversion is one-way. The warning is only in the
> update's release notes: Zigbee2MQTT 2.8 or newer shows it in the update dialog, older
> versions only log it, Home Assistant never shows it. With such a module in the network, do
> not update every device at once, and read
> [INSTALL-ZDMS16-UNTESTED.md](https://github.com/patapovich/open-dimmer/blob/main/docs/INSTALL-ZDMS16-UNTESTED.md)
> first.

> [!IMPORTANT]  
> **From 1.2.0 the ZDMS16 builds need a Zigbee module with 1 MB of flash.** Every ZDMS16-2 seen
> so far has one. On a 512 KB module the firmware stops at its first start-up, before it writes
> anything, and only a wired flash brings the module back.

1. Find your device on [supported_devices.md](./supported_devices.md)
2. Read [known_issues.md](./known_issues.md)
3. **Download** the custom [# Quirks / Converters / Extensions](#quirks--converters--extensions)
4. **Apply** the preferred [# OTA index](#ota-index) (not FORCE)
5. **Restart** HA / Z2M
6. Bring the device closer to the coordinator, or add routers to **boost signal**  
  (Pairing requires stronger signal than normal usage)
7. Ensure **stable power** for no-Neutral switches (big load - non-smart bulb)
8. Optionally, tweak Z2M settings for [# Faster OTA updates](#faster-ota-updates)
9. **Check** for updates (blue cloud button) 
10. **Start** the update (red download button)  
  Progress bar may get stuck at 100% - it's ok

> [!CAUTION]  
> **No power cut from the start of the update until the device is back.** When the download
> ends, the device restarts and the original firmware's bootloader (Tuya's) copies the new
> image into place. A power cut during that copy can make this bootloader write over the
> module's whole 1 MB flash: its identity (MAC address), radio calibration and keys too. The
> module is then lost, and only a wired flash can bring it back, if at all (the identity and
> calibration only from a dump of that same module). Keep the circuit on until the device shows
> up again (step 11; a TS110E about 15 s after the transfer, a ZDMS16-2 up to ~6 minutes): do
> not switch the breaker off, do not work on the mains, and do not convert during a
> thunderstorm. Found in the bootloader of the AVATTO ZDMS16-2 and the TS110E dimmer modules
> (the same one); other Tuya Telink modules may have it too.

11. **Permit join** when it's done (LED blinks if mapped correctly)  
  ⤷ the dimmers keep the stock firmware's network and come back on their own: a TS110E about
  15 s after the transfer (Permit join only if its LED blinks), a ZDMS16-2 after up to
  ~6 minutes (Permit join only if it is still missing ~10 minutes after the transfer)  
12. **Interview** the device **`i`**  
  ⤷ option missing from ZHA, remove and re-pair if needed  
13. **Reconfigure** the device **`🗘`** 
14. Be aware of [## Version update](#version-update) steps
15. Read [faq.md](./faq.md) before reaching out for support

> Hopefully, you now have a working device with custom firmware! 😊  
> *Consider yourself invited to our [Discord](/readme.md#-chat) community!* 

## Version update

**Custom fw ➡ custom fw** update steps (all devices):

1. Check if you have the correct [# OTA index](#ota-index)
2. Read [changelog_fw.md](./changelog_fw.md) (dimmers: also [changelog_home_dimmer.md](./changelog_home_dimmer.md))
3. Remember your configurations and binds  
  (In case update erases them - if mentioned in step 2)
4. Ensure **strong signal**  
5. Ensure **stable power** for no-Neutral switches (big load - non-smart bulb)
6. Optionally, tweak Z2M settings for [# Faster OTA updates](#faster-ota-updates)
7. **Check** for updates (blue cloud button) 
8. **Start** the update (red download button) 
9. **Re-download** the custom [# Quirks / Converters / Extensions](#quirks--converters--extensions) and restart ZHA / Z2M  
  (dimmers: do this before step 7; a normal dimmer update then needs only the Reconfigure of
  step 11, no Interview)
10. **Interview** the device **`i`**  
⤷ option missing from ZHA, remove and re-pair if needed  
(updates endpoints, clusters and identifiers)
11.  **Reconfigure** the device **`🗘`**  
(resets reporting and stuff?, keeps user binds and settings)
12.   Re-do user settings if needed

> *If your device is several versions behind, it will update directly to the latest version.*  
> *One exception: an AVATTO ZDMS16-2 on a build before 1.2.0 takes two updates, see below.*

### AVATTO ZDMS16-2: two updates to 1.2.0

From 1.2.0 the ZDMS16-2's firmware lays the module's flash out in a new way (the Telink SDK's
1 MB map), which gives the firmware more room. A module that runs a custom build before 1.2.0
(1.1.3-...) gets there with **two updates**. It stays in the network and keeps its bindings,
scenes, groups and settings: no pairing again.

What to know before you start:

- **It is one way.** A build before 1.2.0 cannot be installed over the air after the first
  update; going back takes a wired flash ([flashing/](./flashing/)).
- **The module needs 1 MB of flash.** Every ZDMS16-2 seen so far has it. On a 512 KB module the
  firmware stops at its first start-up after the first update (it writes nothing there), and
  only a wired flash brings the module back. Nothing refuses the update by itself: neither
  the build before 1.2.0 nor Zigbee2MQTT looks at the flash size. The check is step 2, and
  the device's page does it for you.
- **Do not skip the transition build** by setting the new image type with an `i47123` token in
  `device_config`: the 1.2.0 image then starts empty, without the network and the settings.
- **Do the second update soon.** The transition build is only the step between: it has no
  `mcu_flasher` (the install and bootloader update of the dimming MCU) and none of the features
  that came with 1.2.0. An `mcu_flasher` job that was armed stays armed and goes on after the
  second update.
- **The first start-up after the first update does the move**: before it joins the network
  again, the module copies its network, bindings and settings into the new layout, checks the
  copy and only then erases the old one. A power cut in the middle is safe: it tries again at
  the next start-up.
- A module that runs the **stock firmware** is converted with one update, as before
  ([Conversion](#conversion)).
- The **TS110E** dimmer module keeps its layout: one update, as always.

The steps:

1. **Download the converter again** and restart Zigbee2MQTT. Take it from the fork's build
   branch, not from upstream's main:
   [`switch_custom.js`](https://github.com/patapovich/tuya-zigbee-switch/tree/home-dimmer_build/zigbee2mqtt/converters).
   Upstream's file has no dimmer definitions: with it Zigbee2MQTT shows the module as
   unsupported, and Home Assistant deletes and re-creates its entities.
2. **Check the flash size.** With the new converter file the device's page shows **Flash size**
   (`flash_size`, among the last fields of the Exposes tab; in Home Assistant a diagnostic
   sensor). It must say `1 MB`. With `512 KB: do not update to 1.2.0` do not update, and please
   [open an issue](https://github.com/patapovich/open-dimmer/issues). Zigbee2MQTT reads it
   when it starts, and the field's refresh button reads it again. The module tells its flash
   size from 1.1.3-d903f5ea: on an older build the field stays empty, and there is no check.
   The field is there until the update is done.
3. **Update** (steps 1-8 above). The update that is offered first is the **transition build**
   (`...-to1m.zigbee`, shown as `1.2.0-ebfc1d3d`).
4. **Update again.** When the device is back, **Check** for updates again: now the current
   build is offered. **Start** it.
5. **Interview**, then **Reconfigure** the device (steps 10-11 above).

The move went well when the device is back with its network and its settings; nothing needs
to be read. For a closer look (a bug report), attribute `65376` (0xff60) of `genBasic` tells
what the start-up did ([how to read it](#reading-an-attribute-of-genbasic)):

| Byte | Value | Meaning |
| --- | --- | --- |
| 2nd: what this start-up did | `1` | it copied the old layout's data |
| | `0` | nothing left to do |
| | `4` | it finished the clean-up |
| 3rd: what the module runs on | `1` | the data copied from the old layout |
| | `3` | the copy failed for good (after 8 attempts): the module started without its network, with its settings. Pair it again |
| | `4` | the copy failed for good (after 10 attempts): the module started empty. Pair it again |

Right after the first update a good answer looks like `[1,1,1,1,207,22,0,0,5,67,0]`, later like
`[1,0,1,1,0,0,0,0,4,0,0]`.

#### Reading an attribute of genBasic

Nothing in an update needs this: it is for a look at what a start-up did, as in a bug report.

With an MQTT message: publish `{"read":{"cluster":"genBasic","attributes":[65376]}}` (with the
attribute's number) to the topic `zigbee2mqtt/<device name>/set`. The answer comes in
Zigbee2MQTT's log as `Read result of 'genBasic'`. It is a list of bytes. Zigbee2MQTT does not
log an answer that is the same as its last log line, so a second identical read shows nothing.

In Home Assistant the message goes out from **Settings > Devices & services**, the MQTT
integration, **Configure**, **Publish a packet**; any MQTT client does the same. The device's
Dev console in Zigbee2MQTT cannot read these attributes: it lists only the ones Zigbee2MQTT
has a name for, and these are the firmware's own.

What was tested before 1.2.0 went out, and what was not:

- **Both updates from the public builds** 1.1.3-d903f5ea and 1.1.3-d983b68a, from either
  firmware slot, on a bench module through the public index: the module kept its network
  address (no new join), its bindings, a scene, its reporting and its settings.
- **An interrupted move:** on a bench module, a reset at seven different steps of the copy (a
  debug build of the transition) and one during the clean-up after it. Each time the next
  start-up finished the move and nothing was lost. A power cut and a failed write at every step
  are covered by the host tests (a model of the flash), not on a module.
- **The downlink hint's fault tests** ([debugging](./contribute/debugging.md)) on the current
  build, steps 1 and 2.
- **A conversion from the stock firmware** on the new layout: on one bench module to which Tuya's
  firmware had been written back by wire. The conversion, the first start-up and the take-over
  of the stock firmware's network worked. That module's stock firmware ran on an old network
  record, so its trust centre link key was out of date. The carry-over of a live stock
  pairing's link key has so far been confirmed only on builds before 1.2.0: if a converted
  module is still missing ~10 minutes after the transfer, Permit join.
- **The dimming MCU's install over the two wires** on 1.2.0: on a read-protected MCU with a
  stand-in for the stock firmware (a read-protected MCU's stock firmware cannot be copied).
- **A sleepy remote joining through** a module on 1.2.0.
- **Not tested:**
  - A conversion of an untested name (ZDMS16-1 and `fjms2pi9`: offered by the default index,
    with a warning) or of an experimental TS110E name (offered only by the experimental
    index). No unit of them has been converted.
  - A module with 512 KB of flash. None has been seen; the new layout hangs at its first
    start-up on one.

# OTA index

The index points to the firmware images.  
We use a link to the latest index (so it's always up-to-date).  

### Changing the index

<details>
<summary> Z2M</summary>  

Apply custom index in the user interface and **restart Z2M:**  
**Z2M ➡ Settings ➡ OTA updates ➡ OTA index override file name**  

Or in `configuration.yaml`:
```yaml
ota:
  zigbee_ota_override_index_location: >-
    LINK_OR_PATH
```

</details>

<details>
<summary> ZHA </summary>  

Edit `homeassistant/configuration.yaml` and **restart HA**:  
(More details: [#62][zha_tips])

```yaml
zha:
  enable_quirks: true
  custom_quirks_path: ./custom_zha_quirks/
  zigpy_config:
    ota:
      extra_providers:
        - type: z2m
          url: LINK_OR_PATH
```

</details>

### Choosing an index

- You can install **Router** or **EndDevice** firmware
- Switch between them by re-installing (update again with FORCE index)
- **Router** can be more responsive
- **EndDevice** is useful for no-Neutral switches, because it draws less power (still more than original fw).  
  It's also useful when you don't want the device to route Zigbee traffic
  (e.g. If it's often powered-off, or if it has poor signal)

> [!WARNING]
> **L-only switches need a big load to function, on any firmware**
> - e.g. 10W dumb bulb is safe 
> - estimated values: >4W for EndDevice, >8W for Router  
> - **not recommended: no-Neutral switch + smart bulb ( <1W when brightness=0 )**  
>   ⤷ dummy load (capactior) may be required

<details>
<summary> <b> Index link format </b> </summary>  

```
https://raw.githubusercontent.com/USER/REPO/refs/heads/BRANCH/zigbee2mqtt/ota/INDEX
```
</details>
<br>

The available indexes **for the main branch** are:  

<details>
<summary> <code> index_router.json </code> </summary>  

- Both L and L+N switches get Router FW
- Both stock and custom FW devices receive updates
```
https://raw.githubusercontent.com/romasku/tuya-zigbee-switch/refs/heads/main/zigbee2mqtt/ota/index_router.json
```
</details>

<details>
<summary> <code> index_router-FORCE.json </code> </summary>  

- Both L and L+N switches get Router FW
- Allows (re-installing FW with the same version number
- Only custom FW devices receive updates
- Useful for switching between operation modes or branches
```
https://raw.githubusercontent.com/romasku/tuya-zigbee-switch/refs/heads/main/zigbee2mqtt/ota/index_router-FORCE.json
```
</details>

<details>
<summary> <code> index_end_device.json </code> </summary>  

- L-only switches get EndDevice FW
- L+N switches do not get anything
- Both stock and custom FW devices receive updates
```
https://raw.githubusercontent.com/romasku/tuya-zigbee-switch/refs/heads/main/zigbee2mqtt/ota/index_end_device.json
```
</details>

<details>
<summary> <code> index_end_device-FORCE.json </code> </summary>  

- L-only switches get EndDevice FW
- L+N switches do not get anything
- Allows re-installing FW with the same version number
- Only custom FW devices receive updates
- Useful for switching between operation modes or branches
```
https://raw.githubusercontent.com/romasku/tuya-zigbee-switch/refs/heads/main/zigbee2mqtt/ota/index_end_device-FORCE.json
```
</details>
<br>

### Dimmers (fork builds)

The AVATTO ZDMS16-2 / ZDMS16-1 and TS110E builds are not in the indexes above. Their index is on
the fork's build branch:

```
https://raw.githubusercontent.com/patapovich/tuya-zigbee-switch/home-dimmer_build/zigbee2mqtt/ota/index_router.json
```

- Router builds only. `index_router-FORCE.json` next to it is for modules that already run the
  custom firmware.
- `index_router-EXPERIMENTAL.json`: the same plus the conversions for TS110E names nobody has
  converted ([ts110e.md](./ts110e.md#other-names-experimental)). Not for normal use: set the
  default index back after a conversion.
- The converter comes from the same branch: [`switch_custom.js`](https://github.com/patapovich/tuya-zigbee-switch/tree/home-dimmer_build/zigbee2mqtt/converters).
  The files on upstream's main do not know the dimmers.
- Zigbee2MQTT takes one override index, and this one lists only the dimmers: with other devices
  of this firmware in the network, merge it with upstream's into one local file
  ([how](https://github.com/patapovich/open-dimmer/blob/main/docs/INSTALL-ZDMS16-2.md#other-tuya-zigbee-switch-devices)).
- The install guides, from the stock firmware on: Open Dimmer's
  [INSTALL.md](https://github.com/patapovich/open-dimmer/blob/main/docs/INSTALL.md) picks the
  one for your dimmer (ZDMS16-2: conversion, the two wires, Open Dimmer). The TS110E in this
  repository: [ts110e.md](./ts110e.md).


> [!NOTE]  
> The custom OTA index appends to the original Z2M index.  
> So your other Zigbee devices will still receive updates normally.

### Faster OTA updates

By default, updates perform slowly to put less strain on the network and ensure stability.  
If your device has good signal and the network is not being actively used, you can lower the duration:

Go to **Z2M ➡ Settings ➡ OTA updates** and tweak the values. More info: [Z2M doc][z2m_ota_speed].  
*50B + 50ms takes less than 5 minutes on an empty network*  
*(default_maximum_data_size and image_block_response_delay).*

# Quirks / Converters / Extensions

Custom quirks / converters / extensions:

- are needed for recognizing the device and exposing all supported features 

- can be updated independently of fw updates (e.g. support new devices)

- are generally backwards-compatible (Use the latest files)

- are not yet submitted to [ZHA][zha-device-handlers], [Z2M][zigbee-herdsman-converters] and [HOMEd][homed-service-zigbee]  
**⤷ manually download and update them**

### Download

<details>
<summary> ZHA steps </summary>  

1. (Re)download them from [`zha/`][quirks] (main branch)  
  ⤷ dimmers (ZDMS16-2 / ZDMS16-1, TS110E): from the [fork's build branch](https://github.com/patapovich/tuya-zigbee-switch/tree/home-dimmer_build/zha) instead  
2. (Re)place them in `homeassistant/custom_zha_quirks/`  
3. Specify the custom quirks path in the configuration file (see [# OTA index](#ota-index))
4. Restart HA to apply
5. Reconfigure device (does not remove user settings or binds)

</details>

<details>
<summary> Z2M steps </summary>  

1. (Re)download them from [`zigbee2mqtt/converters/`][converters] (main branch)  
  ⤷ dimmers (ZDMS16-2 / ZDMS16-1, TS110E): from the [fork's build branch](https://github.com/patapovich/tuya-zigbee-switch/tree/home-dimmer_build/zigbee2mqtt/converters) instead  
2. Create the `external_converters/` folder in `zigbee2mqtt/` or `data/`  
_The path differs depending on version/installation method. The parent folder must already exist._  
The new folder should be at the same level with coordinator_backup.json.  
3. (Re)place them in `external_converters/`
4. Make sure `enable_external_js` is true in Z2M Advanced Settings (or `configuration.yaml`)
5. Restart Z2M to apply
6. Interview + reconfigure device (does not remove user settings or binds)

Read more about external converters in the [Z2M documentation](https://www.zigbee2mqtt.io/advanced/more/external_converters.html)

</details>

<details>
<summary> HOMEd steps </summary>  

1. (Re)download them from [`homed/`][extensions] (main branch)
2. (Re)place them in `/opt/homed-zigbee/external`  
_Or your custom path if you changed it in `homed-zigbee.conf` file (`device/external` setting)._
3. Restart HOMEd Zigbee to apply
4. Reconfigure device (does not remove user settings or binds) or remove it and add again

</details>

### Dimmers under ZHA

The dimmer builds (AVATTO ZDMS16-2 / ZDMS16-1, TS110E) are made for Zigbee2MQTT and tested on
hardware with it only. Under ZHA, with the quirk file of the
[fork's build branch](https://github.com/patapovich/tuya-zigbee-switch/tree/home-dimmer_build/zha):

| | ZHA shows |
|---|---|
| Each channel | A light: on / off and brightness |
| A channel's settings, ZHA's own | Minimum and maximum dimming level, on level, start-up level, default move rate |
| A channel's settings, the quirk's | Those Zigbee2MQTT has, each with the channel's number: start-up behaviour (off, on, previous), wall switch type and mode, fast press, long press from off, double tap to full, dimming curve, fade on and fade off time with their slow zones, hold time, brightness fade time, on level from the wall switch, set brightness while off, auto-off countdown, start boost, lamp compensation, bound remote like the wall switch, bound lights (the bind mode), double and triple press to bound lights and, with two channels, follow with its on and off level. On the TS110E also the start boost's level and fade and the dimming MCU's ramp |
| Wall switch gestures | An event (`zha_event`) per gesture: its command is `single`, `double`, `triple`, `hold`, `release` or `press`, with the channel's endpoint. ZHA offers them as device triggers (first / second button), and a sensor per channel shows the last one |
| Once for the module | Multi-press reset count, firmware update, identify |
| Once for an AVATTO ZDMS16 | The dimming MCU's version, firmware (Open Dimmer or the stock one; also an Open Dimmer install that runs, failed or waits for a power cycle), build and Open Dimmer's health report (uptime, reset cause, zero-cross and UART losses, temperature, settings relocated), as Zigbee2MQTT's diagnostics. Hidden at first, as in Zigbee2MQTT: the two-wire link's job list **MCU flasher**, its **MCU flasher confirm** and **MCU flasher status** |

What a setting does: [Open Dimmer's features](https://github.com/patapovich/open-dimmer/blob/main/docs/FEATURES.md)
for the AVATTO boards, [ts110e.md](ts110e.md) for the TS110E.

Unlike in Zigbee2MQTT:

- The fade on, fade off and hold time and the start boost's fade are in milliseconds, as the
  firmware keeps them (Zigbee2MQTT shows seconds). The brightness fade time is in seconds
- The two "remote like the wall switch" settings are one list (off, hold, double tap, both)
- The settings show on every dimmer. On a ZDMS16 whose dimming MCU still has the stock
  firmware, the ones Open Dimmer keeps do nothing (Zigbee2MQTT hides them there)
- After a new quirk file: restart Home Assistant, then use Reconfigure on the device's page.
  ZHA binds the gestures' cluster only then, and no gesture event comes before it
- The MCU flasher's controls are shown by enabling the three entities on the device's page
  (Zigbee2MQTT: its device option `mcu_flasher`). A job that writes (`install`,
  `update_bootloader`) runs when it was first chosen in **MCU flasher confirm**, within 60 s
  (Zigbee2MQTT: its name written to `mcu_flasher_confirm`). Both lists are empty again after a
  choice, so a step can be repeated. Open Dimmer's install needs none of
  them: the module does it by itself at the first power-up with the two wires in place

Not under ZHA:

- the custom dimming curve's table (the curve `Custom` can be chosen, its points cannot be set)
- the warning the Zigbee2MQTT converter shows for an untested name
- a new interview after a conversion: remove the module and pair it again

How this was checked: `tests/test_zha_dimmers.py` puts ZHA itself (the versions of Home
Assistant 2026.11, and the newest) in front of the firmware built for a PC, for each dimmer
build, with a model of Open Dimmer 2.2.8 behind the AVATTO builds. Every setting is read and
changed through ZHA and compared with the firmware's attribute and, on the AVATTO builds, with
what the dimming MCU got; a wall switch gesture is followed to its event; the dimming MCU's
readings and a confirmed flasher job go from the firmware to ZHA, and `tests/test_zha_mcu.py`
holds their texts to Zigbee2MQTT's. On hardware: a user converted a ZDMS16-2
(`_TZE204_jtbgusdc`) under ZHA in Home Assistant 2026.12; the update over the air, the
settings and the install of Open Dimmer with the MCU flasher worked
([open-dimmer issue #3](https://github.com/patapovich/open-dimmer/issues/3)). The TS110E under ZHA is untried. Reports are welcome in
[open-dimmer's issues](https://github.com/patapovich/open-dimmer/issues).

[quirks]: https://github.com/romasku/tuya-zigbee-switch/tree/main/zha
[converters]: https://github.com/romasku/tuya-zigbee-switch/tree/main/zigbee2mqtt/converters
[extensions]: https://github.com/romasku/tuya-zigbee-switch/tree/main/homed
[zha_tips]: https://github.com/romasku/tuya-zigbee-switch/issues/62
[zha-device-handlers]: https://github.com/zigpy/zha-device-handlers
[zigbee-herdsman-converters]: https://github.com/Koenkk/zigbee-herdsman-converters
[z2m_ota_speed]: https://www.zigbee2mqtt.io/guide/usage/ota_updates.html#advanced-configuration
[homed-service-zigbee]: https://github.com/u236/homed-service-zigbee
