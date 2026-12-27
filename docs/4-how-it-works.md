# 4. How it works

## One visit

```mermaid
flowchart TD
    A[PIR detects motion] --> B{LDR: is it dark?}
    B -- yes --> C[LED on]
    B -- no --> D
    C --> D[Wait for a face, 8 s at most]
    D -- nobody --> N[Nothing: journal only]
    D -- person without a visible face --> H[REFUSED: hidden face]
    D -- face --> E[5 photos, vote of at least 3]
    E -- mask --> H
    E -- not registered --> U[REFUSED: unknown]
    E -- employee --> F[2 random head turns + photo detector]
    F -- fails twice --> P[REFUSED: possible photo]
    F -- passes --> G[ACCESS GRANTED]
    H --> T[Telegram alert with photo]
    U --> T
    P --> T
```

## The AI models

| Task | Model | Why this one |
| --- | --- | --- |
| Find faces and 5 points | YuNet (2023) | Very light, made for small computers, gives the eyes and nose used by the head turn |
| Recognise the person | SFace | Turns a face into 128 numbers; included in OpenCV |
| Detect a mask | AIZOO FaceMaskDetection | Trained on faces with and without masks |
| Detect a person without a face | NanoDet | Finds a balaclava or a person who hides |
| Detect a photo or a screen | MiniFASNet V2 | Trained to separate real skin from paper and screens |

All models run on the Pi. No image goes to a cloud AI. Only alert photos leave the Pi, towards Telegram.

## Recognition

Each employee has 12 or more face samples, saved as numbers only. A visitor's similarity with an employee is the
average of the 3 closest samples, from −1 to 1. The threshold is **0.50**, stricter than the 0.363 of the OpenCV
example, because letting a stranger in is worse than asking an employee to try again. A score between 0.36 and 0.50
is "unsure": 5 more photos are taken, up to 3 times.

## Head turn

The nose stands out from the face. When a real head turns by an angle A:

- the visible distance between the eyes is multiplied by cos(A);
- the nose moves sideways by *depth* × tan(A).

AiPi Gate measures both and computes the **depth**: about 0.4 for a real head and about 0 for a flat photo. A turn
counts when the nose moves by at least 0.20, on the requested side, with a depth of at least 0.20, in 2 images in a row.

The test also fails if the face disappears for 1 second, jumps to another place, changes identity, or if a second
person appears. The two directions are random, so a prepared video has at best 1 chance in 4 per attempt.

## Remote orders

The laptop never sends the password. The Pi gives a random number used once, and the laptop answers with
HMAC-SHA256(password, number + order). A recorded order is refused the second time.

HTTP is not encrypted: a person on the same Wi-Fi can read the two pages, but cannot forge an order. This is why the
control page is read only and shows no name and no photo, and why the camera image is off by default (`show_camera`).

## The code

| File | Role |
| --- | --- |
| `aipigate/app.py` | Main loop: motion, visit, result |
| `aipigate/door.py` | The three steps of a visit |
| `aipigate/decision.py` | Voting rules |
| `aipigate/liveness.py` | Head-turn geometry and rules |
| `aipigate/people.py`, `enroll.py` | Employees |
| `aipigate/vision/` | The AI models |
| `aipigate/camera.py`, `hardware.py` | Webcam, PIR, LDR, LED |
| `aipigate/telegram.py`, `journal.py`, `display.py`, `remote.py` | Alerts, journal, screen, remote orders |
| `aipigate/web/` | Visitor's screen and control page |
| `aipigate/doctor.py`, `report.py`, `cli.py` | Diagnosis, test results, commands |

`decision.py` and `liveness.py` contain no camera or sensor code, so every rule is tested automatically.

Next: [5. Tests and demonstration](5-tests-and-demo.md)
