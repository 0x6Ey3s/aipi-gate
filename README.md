# AiPi Gate

**It knows your face. It checks you're real.**

AI face access control for datacenter doors, running entirely on a Raspberry Pi 4. AiPi Gate recognises registered
employees, refuses strangers and hidden faces, detects photo spoofing with a random head-turn test, and sends Telegram
alerts.

![Screens shown to the visitor](docs/images/screens.png)

## What it does

| Situation at the door | Decision | Telegram alert |
| --- | --- | --- |
| Registered employee who passes the head-turn test | **Granted** | No |
| Unknown person | Refused | Photo |
| Mask, balaclava or hidden face | Refused | Critical, with photo |
| Photo or screen showing an employee | Refused | Critical, with photo |
| Employee with an unknown person | Refused | Photo |
| Motion, but nobody | Nothing | No |
| Webcam unplugged | Refused | Technical |
| Forged or replayed remote order | Refused | Security |

At night, the LDR detects darkness and the LED lights the face during the check.

## How it works

```mermaid
flowchart LR
    PIR[PIR: motion] --> LDR[LDR: dark? LED on]
    LDR --> CAM[Webcam: 5 photos]
    CAM --> ID[Who is it? YuNet + SFace]
    ID --> LIVE[Live person? Head turn + MiniFASNet]
    LIVE --> OK[Access granted]
    ID --> NO[Refused + Telegram]
    LIVE --> NO
```

The original part is the **random head-turn test**. The nose stands out from the face, so it moves between the eyes when
a real head turns. On a flat photo it does not, even if the photo is tilted. The geometry is explained in
[How it works](docs/4-how-it-works.md#head-turn).

## Quick start

On a Raspberry Pi 4 with Raspberry Pi OS 64-bit:

```bash
git clone https://github.com/0x6Ey3s/aipi-gate.git
cd aipi-gate
bash scripts/install.sh && sudo reboot
```

Then:

```bash
cd ~/aipi-gate && source .venv/bin/activate
python -m aipigate setup            # Telegram and remote password
python -m aipigate doctor           # checks every part
python -m aipigate enroll Ahmed     # register an employee, with consent
python -m aipigate run              # start the door
```

Open `http://ADDRESS_OF_THE_PI:8080` on the laptop: it is the visitor's screen, in French or English. A 3D head
shows the movement to do, and the screen opens like a door when access is granted. The guard's page is at `/control`: live status, visits of the day (one network port per hour), journal
with search and Excel export, and system messages.

![Control page](docs/images/control.png)

*Example data*

## Guides

1. [Hardware setup](docs/1-hardware.md): parts, wiring, position at the door
2. [Software installation](docs/2-installation.md): from the empty SD card to the first visit, and problems
3. [Telegram setup](docs/3-telegram.md)
4. [How it works](docs/4-how-it-works.md): models, rules and code
5. [Tests and demonstration](docs/5-tests-and-demo.md): measures, tuning, attacks, limits

## Commands

All commands start with `python -m aipigate`.

| Command | Use |
| --- | --- |
| `setup`, `telegram-test` | Connect and test Telegram |
| `doctor` | Check software, models, power, camera, GPIO, Telegram |
| `enroll NAME [--add] [--night]` | Register an employee, or add samples |
| `people`, `remove NAME` | List or delete employees |
| `light`, `live-check` | Tune the LDR and the live test |
| `run [--keyboard] [--expect WHO]` | Start the door, without sensors, or in test mode |
| `events [--csv FILE]`, `report` | Journal and test results |

## Test results

These results were obtained **on a computer, not on a Raspberry Pi**, before any test with the real webcam and sensors.
Measure your own results with [the test guide](docs/5-tests-and-demo.md) and use those in the report.

| Test | Result |
| --- | --- |
| Automated tests | 154 of 154 passed |
| Recognition at threshold 0.50, 40 people, 400 images | 0 false matches, 0 employees missed |
| Strangers at the door, full visits | 20 of 20 refused |
| Still, tilted and curved photos of employees, head turn only | 69 of 70 refused; one strongly curved photo passed |
| Simulated employees, normal head turn (40°) | 20 of 20 admitted in 2 attempts at most |
| Masks drawn on faces | 40 of 40 detected |

The faces come from the [AT&T Database of Faces](https://www.cl.cam.ac.uk/research/dtg/attarchive/facedatabase.html)
(AT&T Laboratories Cambridge): small grey images with even light, easier than a real door. The head turns are a 3D
simulation, and the photo attacks are simulated too.

Run the automated tests with `pip install -r requirements-dev.txt && python -m pytest`.

## Security and privacy

- Faces are saved as numbers, never as photos. Only refused visitors are photographed, and those photos are deleted
  after 7 days.
- `secrets.json` and `data/` are ignored by Git. Never publish them.
- Register only people who agreed in writing, and delete them after the presentation. In Morocco, real use of facial
  recognition is subject to the CNDP and Law 09-08.
- AiPi Gate is a teaching prototype. It has no electric lock and must not protect a real datacenter alone. See the
  [known limits](docs/5-tests-and-demo.md#known-limits).

## Credits

Project by 0x6Ey3s. AI models: OpenCV Zoo (YuNet, SFace, NanoDet), AIZOO and Minivision. Font: Archivo (SIL Open Font License). Sources and licences are
in [models/README.md](models/README.md).
