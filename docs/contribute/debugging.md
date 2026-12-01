# Debugging

[3D_model]: https://www.printables.com/model/763948-tuya-cbu-flashing-jig


Currently, debugging is very rudimentary.  

It consists of adding **prints in the code** and building with the DEBUG flag enabled.  
(See [`make_scripts/make_debug_single.sh`](/make_scripts/make_debug_single.sh).)  

After you flash the debug build, the device will output messages to the **UART TX pin**.  
The TX pin is usually shared with the B1 GPIO pin. Check the [diagrams/](../diagrams/)  
It is defined in [app_cfg.h](/src/telink/configs/app_cfg.h).  

You can safely power and use the device with 3.3V DC from the programmer.  
It behaves exactly the same way it does when powered with 220V AC.

> [!WARNING]  
> Do not open the device while connected to mains!  
> Do not connect both mains voltage and 3.3V at the same time!  

Attach a probe to the TX pin of the switch and connect it to the RX pin of the receiver.  
(You no longer need the SWS and RST connections. These are only for flashing.)  

There are multiple options available for keeping the wires connected:  
soldering, pogo-pins, [3D printed jig][3D_model], laser cut jig, PCBite kit, holding them with your hand.  
You might need to desolder some components to access the pins.

Use this command to find the port:

```bash
ls -l /dev/serial/by-id
```

Make sure the port is not already in use (stop the flasher) and  
start the serial monitor with this command (update the port):

```bash
sudo minicom -b 115200 -o -D /dev/ttyUSB0
```

## Bench: a black hole for one address (the downlink hint)

The routers with the downlink hint ([src/zigbee/downlink_hint.h](/src/zigbee/downlink_hint.h):
every router, the ZDMS16-2 from its normal build on the 1 MB map, not its transition build) tell
the coordinator when the route to one of their end device children is dead. Their debug builds
(`MCU_DUMP=1`) have **Basic 0xff62** (uint32, write) to make that fault on the bench: the router
takes every frame for one address (MAC ACK) and drops it, sending nothing.

| bits | meaning |
|---|---|
| 0..15 | the address |
| 16..23 | frames to drop; 255: no count, until the time is up |
| 24..29 | for at most this many minutes |
| 30 | APS ACK frames only |
| 31 | instead: send one hint about the address now (no child check, no limits) |

Reading it gives what is left (the count goes down), 0 once it has ended (after its time: from
the next frame the router gets). Writing 0 ends it.
Examples for the address 0x1234: `0x80001234` (2147488308) sends one hint now; `0x45021234`
(1157763636) drops the next 2 APS ACKs within 5 minutes; `0x0FFF1234` (268374580) drops every
frame for 15 minutes.

Two routers of this firmware, debug builds, neither of them a ZDMS16-2 on its transition build
(it has no hint): P, the parent of a sleepy end device E, and R, another router. A sniffer shows
each step: NWK commands (status 0x03, route request 0x01, reply 0x02), the MAC next hop of the
coordinator's frames for E, the frame pending bit of P's ACKs to E's polls. No Zigbee2MQTT reads
of E during a step unless the step says so: a failed read makes the host look for a route too.

1. **Does the coordinator take a hint from any router?** Write `0x80000000 + E` to R. Expect a
   NWK Network Status from R to 0x0000 (status 0x02, destination E), the coordinator's route
   request for E within about 100 ms, P's route reply for E, and the next frame for E
   delivered. Three times, 2 minutes apart.
2. **The parent's detector** (P is the black hole for its own child: what comes down vanishes
   before the hint sees it). On P write `0x45020000 + E`, then make E send a frame
   that asks for an APS ACK (a read of E right after it woke up: its answer asks for one).
   Expect E's first APS retry 2 s later, at once P's status about E and the coordinator's route
   request, and the ACK of E's second retry delivered. With 3 ACKs dropped (`0x45030000 + E`) E
   may give the coordinator up: at its next press it then asks for the coordinator's address, and
   P sends a hint (if a minute has passed since the first: P's gap for E). Not every remote does:
   an IKEA STYRBAR on its firmware 2.4.16 went on with plain commands in two runs, and the hint
   at its first retry was enough. With every frame dropped for 15 min (`0x0FFF0000 + E`) and E kept busy:
   P's hints at most 0, 60, 180, 420 and 900 s after the first. A day without a drop: no hint.
3. **A real upstream black hole.** Put R where the coordinator's frames for E go through it and
   E is not its child (check the next hops first), then on R write `0x0FFF0000 + E`. Expect E's
   frames to get no answer, P's hint at E's first APS retry or address request, and a new route
   for E that avoids R. If the new route goes through R again, only the bounded hints follow.

A remote that gave the coordinator up may need a power cycle to work again.
