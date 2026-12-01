# Zigbee Endpoints in Firmware

> Read this document if you want to directly bind the device or add it to a group.

As the firmware supports multi-channel (multi-gang) devices, it uses Zigbee endpoints to handle command routing. Zigbee endpoints are numbered, starting from one. For each endpoint, only one instance of a specific function can exist. For example, there can only be a single relay (`OnOffCluster`) attached to endpoint 1. This document explains how the firmware assigns and uses endpoints.

If the device is an N-gang switch module, the firmware will use `2 × N` endpoints. The first N endpoints are used for "client" (output) OnOff clusters, which can control other Zigbee devices via direct bindings. The next N endpoints (endpoints N+1 to 2×N) are used for "server" (input) OnOff clusters, which are directly linked to physical relays.

Here is an example table:

| Endpoint | Clusters     | Description                                                                                  |
|----------|--------------|----------------------------------------------------------------------------------------------|
| 1        | OnOff client | Binding to control other Zigbee devices                                                      |
| ...      | OnOff client | ...                                                                                          |
| N        | OnOff client | Binding to control other Zigbee devices                                                      |
| N+1      | OnOff server | Controls Relay 1 state. Add to a group or bind it with another device to control the relay.  |
| ...      | OnOff server | ...                                                                                          |
| 2N       | OnOff server | Controls Relay N state. Add to a group or bind it with another device to control the relay.  |

## Usage Examples

### Controlling a Smart Bulb

If you have a 2-gang module and want its second button to control a smart bulb via Zigbee direct communication:

Bind endpoint 2 of your device to endpoint 1 of the bulb, and bind the `OnOff` cluster, as shown in the screenshot:

![bulb binding](/docs/.images/bind_bulb.png)

### Creating a Zigbee Group

If you have two 2-gang devices and want to group the first relay of both devices, you should add endpoint 3 of both devices to the same group, as shown in the screenshot:

![add to group](/docs/.images/add_to_group.png)

## Dimmers

A dimmer board (`DM<n>` in the config, e.g. the AVATTO ZDMS16-2 and the Tuya TS110E) has its lights first,
then, on the `dimmer_only` builds, one endpoint per wall switch:

| Endpoint | Clusters | Description |
|----------|----------|-------------|
| 1 .. n | On/Off, Level Control, Ballast Configuration, On/Off Switch Configuration, Scenes, Groups, Identify, Multistate Input (the wall switch gestures; servers) | The lights: bind a remote or another switch to them, or add them to a group. Endpoint 1 also has the Basic cluster with the module's settings |
| n+1 .. 2n | On/Off, Level Control, Scenes (clients) | The wall switch of light 1 .. n: the Bind source for the lights and groups that follow it (`bind_mode`) |

For example, to have a 2-gang dimmer's first wall switch also switch a group of bulbs, bind endpoint 3
(On/Off, Level Control) to that group.

A remote or another switch bound to a light (Level Control) dims it with Move and Stop, the way the
remote sends; a Move with On/Off down turns the light off at the bottom, as ZCL says. A switch with
one button for both ways only alternates up and down from hold to hold (this firmware's own switches
do, starting up). For such a switch the ZDMS16-2 and ZDMS16-1 (their normal builds on the 1 MB
map) and the TS110E (from 1.2.0) can take the hold like their wall switch's: `remote_hold_like_wall_switch` of
the light (bit 0 of Level Control 0xff13). The light then picks the way of each hold: a hold with on/off from off comes on at the
minimum and goes up; at or near the minimum up, at or near the maximum down; the other way when the
hold starts within 2 s of the last one's end; else towards the far end. Down it stops at the minimum
and stays on. The release and the speed stay the remote's. Leave it off (the default) for a remote
with separate up and down buttons.

Bind such a switch to the light one way only. If it reaches the light twice (bound to the light
and to a group of it), each hold's Move comes twice: a second Move within 0.5 s of the hold's
start counts as the same hold, a later one as the next hold (its Stop lost), which goes the other
way. Zigbee2MQTT shows the setting on the ZDMS16-2 with the Open Dimmer settings: with Open
Dimmer 2.2 or later on the MCU, or with the device option `open_dimmer_settings: show`; on the
TS110E always. A module build without it (the ZDMS16-2's on the 512 KB map or its transition, a
TS110E build before 1.2.0) refuses it.

A switch that sends one Toggle per tap can also take the light to full with a double tap, as the
wall switch's double tap does: `remote_double_tap` of the light (bit 1 of the same attribute;
Zigbee2MQTT reads the attribute before it writes one of the two settings and keeps the other
one). This firmware's switches do that in the momentary mode with `action_mode` toggle_simple (the
default): at the release with the default `binded_mode` short_press, at the press with
press_start. With on_off, off_on or a smart toggle of a relay they send On or Off, which the
setting leaves alone. The same builds have it, and it is off by default: every Toggle acts at
once. With it on:

- a Toggle that would switch the light off waits 0.5 s. A second Toggle in that time takes the
  light to full (in 0.4 s) and the off never happens; without one the off comes at the end;
- a Toggle that switches the light on acts at once; a second one within 0.5 s takes it to full
  instead of off;
- after a double tap the next Toggle starts again: a third tap is a first one.

Every Toggle that switches the light off then comes 0.5 s later, also a toggle from Home
Assistant or Zigbee2MQTT. On, Off and the level commands act at once as before. One of them
within the 0.5 s, any off of the light (also the wall switch's or a countdown's) or, with Open
Dimmer and on the TS110E, a gesture of the wall switch in the normal `switch_mode` drops a waiting
off. A Stop does not, and with the ZDMS16-2's factory MCU a wall switch hold does not either (only
its off does). An On or a
level command leaves the 0.5 s that a Toggle's on opened as they are: a hub that sets the light
right after it comes on (such as Adaptive Lighting's adapt on turn-on) does not get in the way of
a double tap from off. An off of the light ends them. 0.5 s is Open Dimmer's own tap gap (0.4 s)
with room for the radio and the switch.
