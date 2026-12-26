# 1. Hardware setup

Time needed: about 45 minutes. Everything comes from the project specification.

## Parts

| Part | Role |
| --- | --- |
| Raspberry Pi 4 + microSD card, 16 GB or more | Runs everything |
| USB-C power supply, 5 V 3 A | A phone charger is often too weak |
| D63 USB webcam | Photos of visitors |
| PIR sensor | Detects motion |
| LDR (light sensor) + 1 µF capacitor | Detects darkness |
| LED + 330 Ω resistor | Lights the face at night |
| Breadboard and wires | Connections |
| Laptop | Screen for the visitor, remote control and attack tests |
| Phone hotspot | Wi-Fi for the Pi and the laptop, Internet for Telegram |

## Wiring

**Switch the Pi off (`sudo poweroff`) and unplug it before touching any wire.**

![Wiring diagram](wiring.svg)

| Part | Leg | Pi pin | Name |
| --- | --- | --- | --- |
| PIR | VCC | 2 | 5 V |
| PIR | OUT | 11 | GPIO17 |
| PIR | GND | 6 | GND |
| LED | long leg (+), through the 330 Ω resistor | 13 | GPIO27 |
| LED | short leg (−) | 14 | GND |
| LDR | leg 1 | 1 | 3.3 V |
| LDR | leg 2, joined with capacitor (+) | 7 | GPIO4 |
| Capacitor | (−), the side with the stripe | 9 | GND |

### Rules that protect the Pi

- A GPIO pin accepts 3.3 V at most. Only the VCC of the PIR goes to 5 V.
- The common PIR module (HC-SR501) sends 3.3 V on OUT. If yours is another model, check its data sheet first.
- Follow the names printed on the PIR: the order of its pins changes between models.
- Never connect the LED without its resistor.
- Ask a second person to check every wire before you plug the Pi in.

### If the LDR is on a small module (VCC, GND, DO)

Do not use the capacitor. Connect VCC to pin 1 (3.3 V), GND to pin 9 and DO to pin 7. Then write
`ldr_type = "module"` in `config.toml`. If day and night are swapped, write `module_dark_level = 0`.

### If the LDR or the capacitor is missing

Write `ldr_type = "none"`. AiPi Gate then judges the darkness from the webcam image.

## PIR adjustment

On an HC-SR501, turn the **time** screw to the minimum and set the **sensitivity** screw to the middle.
The sensor needs about one minute after power-on before it is stable; AiPi Gate waits for it.

## Position at the door

| Item | Position |
| --- | --- |
| Webcam | At face height, pointing straight at the visitor |
| Visitor | Mark a spot on the floor, 50 to 60 cm from the webcam |
| LED | Right beside the webcam, pointing at the face |
| LDR | Away from the LED and from the laptop screen |
| PIR | Pointing at the approach path, not at a window or a heater |
| Laptop screen | Under or beside the webcam, facing the visitor |
| Background | No bright window behind the visitor |

One small LED only lights a face at short range. Test it early with the lights off.

Next: [2. Software installation](2-installation.md)
