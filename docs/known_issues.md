*Open the **Outline** (table of contents) from the top right.*  

# ⚠️ Open issues

*Issues affecting the **latest version***

### Dimmers (ZDMS16-2 / ZDMS16-1, TS110E; this fork's builds)

- A power cut right after a conversion from the stock firmware can destroy the module
  ([updating.md](./updating.md#conversion))
- From 1.2.0 the ZDMS16 firmware needs a Zigbee module with 1 MB of flash, and the move to 1.2.0
  is one-way ([two updates](./updating.md#avatto-zdms16-2-two-updates-to-120))
- The ZDMS16-1 and the `fjms2pi9` names are untested but offered by the default index; other
  TS110E names are experimental ([ts110e.md](./ts110e.md#other-names-experimental))
- Made for Zigbee2MQTT. ZHA gets each channel as a light with its settings, the wall switch
  gestures as events, the dimming MCU's readings and the MCU flasher, but no custom curve
  table; one ZDMS16-2 has been converted under ZHA by a user, the TS110E is untried there
  ([updating.md](./updating.md#dimmers-under-zha)). HOMEd gets nothing
- Zigbee2MQTT publishes the converter file's whole text in one MQTT message
  (`zigbee2mqtt/bridge/converters`), and a broker that takes at most 1 MB per message (EMQX
  by default) refuses a larger one. The file of the builds up to 1.2.0-7005a5d0 is 1.3 MB:
  take the newer file, which has no indentation and comments and fits, or raise the broker's
  limit (EMQX: `mqtt.max_packet_size`). Mosquitto's default is far above it
- Report dimmer problems in [open-dimmer's issues](https://github.com/patapovich/open-dimmer/issues), not in upstream's tracker

### Bugs

- TLSR8253 512KB devices (HOBEIAN, Zbeacon) have severe issues, not recommended currently!
  - Switch randomly toggles ([#289](https://github.com/romasku/tuya-zigbee-switch/issues/289))
  - Bad router: causes other devices to disconnect ([#501](https://github.com/romasku/tuya-zigbee-switch/issues/501))
  - Not working at all ([#403](https://github.com/romasku/tuya-zigbee-switch/issues/403))
- *Power-on behavior* doesn't fully work on some devices
- Press event missing on very short single presses ([#438](https://github.com/romasku/tuya-zigbee-switch/issues/438))
- Telink Router sometimes unavailable? ([#255](https://github.com/romasku/tuya-zigbee-switch/issues/255))
- *momentary_nc* not working after power loss.  
  (Apply the setting again)

### Power draw

- The cusom firmware draws more current than the original
- As a result, the **minimum Load increases for *no-Neutral devices*!**  
  - estimated values: >4W for EndDevice, >8W for Router
  - smart bulbs not recommended (<1W when brighness=0)  
    ⤷ dummy load (capactior) may be required

### End_device does not respond to Zigbee group commands
- same issue on stock firmware (Zigbee limitation)
- work-around: use Home Assistant groups or Router firmware

### Failed to read state of 'Switch' after reconnect 

- error shows up every time the switch reboots
- **can safely be ignored**, doesn't mean anything  
- discussion: [#40](https://github.com/romasku/tuya-zigbee-switch/issues/40)

<br>

# ✅ Closed issues

*Some of the already already fixed issues, only present on **old fw versions**.*

### (< 1.1.3) Telink End_device unreachable from Z2M after a while
- **fixed in latest build** (force update if affected)
- work-around: set Z2M 'Availablility check' to 10 mins or use Router firmware
- discussion: [#217](https://github.com/romasku/tuya-zigbee-switch/issues/217)

### (= v1.1.0) Devices can't update OTA
- Keep this version or flash by wire

### (< v1.0.18) Custom config string bricks unit
- Interacting with the *device config* field **immediately bricks 3-4 gang devices**
- Recover: flash by wire

### (< v1.0.17) 4-gang devices can't update OTA 
- Ask for support or flash by wire