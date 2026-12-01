*Open the **Outline** (table of contents) from the top right.*  

# Updating OTA

This page describes **converting** and **updating** supported devices **wirelessly.**

- ***Zigbee2MQTT is heavily recommended***
- *ZHA can't re-interview and update pinouts*
- *HOMEd supports only local updates and can't edit pinouts*
- *Dimmers (AVATTO ZDMS16-2 / ZDMS16-1, TS110E; this fork's builds) are made and tested with
  Zigbee2MQTT only. The ZHA quirk covers on / off / level and, per channel, min level, max
  level and the switch type: none of the other dimmer settings, no install or update of Open
  Dimmer, no warning for untested names. HOMEd has no dimmer support.*

> [!CAUTION]  
> The main branch is generally safe. However, bugs in the code **can brick your device**.  
> - Recover or restore: [flashing/](./flashing/)  
> - Restoring the original FW requires a memory dump of the stock device: [`bin/_factory/`](../bin/_factory/)

- To receive custom FW updates, your ZHA / Z2M instance must have a **custom OTA index** applied.  
- To use the new features, you must **download and regularly update the quirks / converters / extensions**.  

## Conversion

**Original fw ➡ custom fw** update steps (only Telink devices):  

> [!CAUTION]  
> **Dimmers (this fork's builds): untested names are offered like any other update.** With the
> fork's index and converter, Zigbee2MQTT and Home Assistant also offer the conversion to stock
> AVATTO ZDMS16-1 modules (`_TZE284_nqqylykc`, `_TZE204_nqqylykc`, `_TZE204_5cuocqty`,
> `_TZE204_huu3td85`, `_TZE284_huu3td85`, `_TZE204_2cyb66xl`) and to the ZDMS16-2 names
> `_TZE204_fjms2pi9` / `_TZE284_fjms2pi9` (stock `appVersion` 74..78). No unit of these names
> has been converted, and the conversion is one-way. The warning is only in the update's
> release notes: Zigbee2MQTT 2.8 or newer shows it in the update dialog, older versions only
> log it, Home Assistant never shows it. Do not update every device at once with such a module
> in the network, and read [other-boards.md](https://github.com/patapovich/open-dimmer/blob/main/docs/other-boards.md) first.  
> From 1.2.0 the ZDMS16 builds need a Zigbee module with 1 MB of flash (every ZDMS16-2 opened
> so far has one): on a 512 KB module the firmware does not start.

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
> **No power cut in the minutes after the transfer.** When the download ends, the device
> restarts and the original firmware's boot loader (Tuya's) copies the new image into place.
> A power cut during that copy can make this boot loader write over the module's whole 1 MB
> flash: its identity (MAC address), radio calibration and keys too. The module is then lost,
> and only a wired flash can bring it back, if at all (the identity and calibration only from
> a dump of that same module). Keep the circuit on until the device shows up again (step 11):
> do not switch the breaker off, do not work on the mains, and do not convert during a
> thunderstorm. Found in the boot loader of the AVATTO ZDMS16-2 and the TS110E dimmer modules
> (the same one); other Tuya Telink modules may have it too.

11. **Permit join** when it's done (LED blinks if mapped correctly)  
  ⤷ the dimmers (ZDMS16-2, TS110E) keep the stock firmware's network and come back on their own:
  Permit join only if the LED blinks  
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
  (TS110E: before the update, see [ts110e.md](./ts110e.md#updating-a-unit-that-runs-an-earlier-build))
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

1. Do steps 1-8 above. The update that is offered first is the **transition build**
   (`...-to1m.zigbee`, shown as `1.2.0-ebfc1d3d`).
2. When the device is back, **Check** for updates again: now the current build is offered.
   **Start** it.
3. Do steps 9-12 above (the converter, interview, reconfigure). **Take the converter from the
   fork's build branch**, not from upstream's main: [`switch_custom.js`](https://github.com/patapovich/tuya-zigbee-switch/tree/home-dimmer_build/zigbee2mqtt/converters).
   Upstream's file has no dimmer definitions: with it Zigbee2MQTT shows the module as
   unsupported, and Home Assistant deletes and re-creates its entities.

What to know before you start:

- **It is one way.** A build before 1.2.0 cannot be installed over the air after the first
  update; going back takes a wired flash ([flashing/](./flashing/)).
- **The module needs 1 MB of flash.** Every ZDMS16-2 seen so far has it. On a 512 KB module the
  first update does not start up, and only a wired flash brings the module back. To check before
  you start: read attribute `65365` (0xff55) of `genBasic`, endpoint 1, as described below for
  `65376`. The third byte must be `20` (0x14, 1 MB), as in `[1,0,20,...]`. With `19` (0x13,
  512 KB) do not update, and please
  [open an issue](https://github.com/patapovich/open-dimmer/issues). The attribute came with
  1.1.3-d903f5ea: an older build cannot answer the read, and there is no check on it.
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
- **To check the result**, read attribute `65376` (0xff60) of cluster `genBasic`, endpoint 1 (in
  Zigbee2MQTT: the device's Dev console, or publish
  `{"read":{"cluster":"genBasic","attributes":[65376]}}` to `zigbee2mqtt/<device name>/set`; the
  answer comes in Zigbee2MQTT's log as `Read result of 'genBasic'`). The answer is a list of bytes. The second byte is
  what this start-up did (`1`: it copied the old layout's data, `0`: nothing left to do, `4`: it
  finished the clean-up) and the third what the module runs on (`1`: the data copied from the
  old layout). Right after the first update a good answer looks like
  `[1,1,1,1,207,22,0,0,5,67,0]`, later like `[1,0,1,1,0,0,0,0,4,0,0]`. A third byte of `3` or `4`
  means the copy failed for good (after 8 and 10 attempts) and the module started without its
  network (`3`: with its settings, `4`: empty): pair it again.
- A module that runs the **stock firmware** is converted with one update, as before
  ([Conversion](#conversion)).
- The **TS110E** dimmer module keeps its layout: one update, as always.
- **Open Dimmer 2.2.8 needs the dimming MCU's bootloader v3.** A module whose MCU was installed
  with a build before 1.1.3-d903f5ea has v2 and keeps its Open Dimmer version until the
  `update_bootloader` job has run (after the second update, over the two wires):
  [Open Dimmer, bootloader v3](https://github.com/patapovich/open-dimmer/blob/main/docs/UPDATING.md#bootloader-v3-for-228).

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
  record, so its trust centre link key was out of date: the key of a live stock pairing carried
  over has only been seen on builds before 1.2.0.
- **The dimming MCU's install over the two wires** on 1.2.0: on a read-protected MCU with a
  stand-in for the factory firmware (a factory MCU cannot be copied), and the bootloader update
  from v2 to v3 with the public build's own v2 and Open Dimmer 2.2.6.
- **A sleepy remote joining through** a module on 1.2.0.
- **Not tested:** no unit has been converted of the untested names (ZDMS16-1 and `fjms2pi9`:
  offered by the default index, with a warning) or of the experimental TS110E names (offered
  only by the experimental index); and a module with 512 KB of flash (none has been seen: the
  new layout does not start on one).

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
  converted ([ts110e.md](./ts110e.md#other-names-experimental)). Not for normal use.
- The converter comes from the same branch: [`switch_custom.js`](https://github.com/patapovich/tuya-zigbee-switch/tree/home-dimmer_build/zigbee2mqtt/converters).
  The files on upstream's main do not know the dimmers.
- Zigbee2MQTT takes one override index, and this one lists only the dimmers: with other devices
  of this firmware in the network, merge it with upstream's into one local file
  ([how](https://github.com/patapovich/open-dimmer/blob/main/docs/INSTALL.md#other-tuya-zigbee-switch-devices)).
- The whole way from the stock firmware: AVATTO ZDMS16-2 (conversion, the two wires, Open
  Dimmer): [Open Dimmer INSTALL.md](https://github.com/patapovich/open-dimmer/blob/main/docs/INSTALL.md). TS110E: [ts110e.md](./ts110e.md).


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

[quirks]: https://github.com/romasku/tuya-zigbee-switch/tree/main/zha
[converters]: https://github.com/romasku/tuya-zigbee-switch/tree/main/zigbee2mqtt/converters
[extensions]: https://github.com/romasku/tuya-zigbee-switch/tree/main/homed
[zha_tips]: https://github.com/romasku/tuya-zigbee-switch/issues/62
[zha-device-handlers]: https://github.com/zigpy/zha-device-handlers
[zigbee-herdsman-converters]: https://github.com/Koenkk/zigbee-herdsman-converters
[z2m_ota_speed]: https://www.zigbee2mqtt.io/guide/usage/ota_updates.html#advanced-configuration
[homed-service-zigbee]: https://github.com/u236/homed-service-zigbee
