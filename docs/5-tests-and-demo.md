# 5. Tests and demonstration

## Measure your own results

Start AiPi Gate in test mode and say who will be presented. Every visit is then recorded with the expected answer.

```bash
python -m aipigate run --no-wait --expect employee   # then unknown, hidden, photo
python -m aipigate report                            # results table
python -m aipigate events --csv results.csv          # all details, for the graphs
```

| Test | Trials | Command | Target |
| --- | --- | --- | --- |
| Employee, room lit | 30 | `--expect employee` | At least 27 |
| Employee, dark | 30 | `--expect employee` | At least 24 |
| Unknown person | 30 | `--expect unknown` | 30 |
| Printed photo and phone photo of an employee | 30 | `--expect photo` | At least 29 |
| Mask, scarf, balaclava | 20 | `--expect hidden` | At least 18 |

The report gives the 95% interval of the true rate. Even 30 out of 30 means "above 88%", never "100%".
A photo may also be reported as `unknown` when the face is not recognised on it: access is still refused.

## Tuning

Run `python -m aipigate live-check`, then look straight, turn your head, and show a photo of a face.

| What you see | What to change in `config.toml` |
| --- | --- |
| Real faces have a live score close to photos | Improve the light first. If photos and faces overlap, set `photo_check = false`: the head turn still works |
| Real faces well above photos, but below 0.70 | Set `min_live_score` halfway between the two |
| LEFT and RIGHT are swapped | `mirrored = true` |
| Employees are not recognised | Register them again in the light of the demonstration, then `--add --night` |
| A stranger is taken for an employee | Raise `threshold` to 0.55 |
| "Head did not turn in time" for real people | Ask for a clearer turn, or set `seconds_per_step = 10` |

Changing `threshold` moves errors from one side to the other. Measure both after every change.

## Attack the remote control

On the laptop, copy `tools/remote.py`. It needs only Python. Attack only your own AiPi Gate.

```bash
python remote.py 192.168.43.20 status
python remote.py 192.168.43.20 disarm --attack no-password      # REFUSED + Telegram alert
python remote.py 192.168.43.20 disarm --attack wrong-password   # REFUSED
python remote.py 192.168.43.20 disarm --attack replay           # first ACCEPTED, then REFUSED
python remote.py 192.168.43.20 arm
```

Telegram receives at most one attack alert every 30 seconds. The journal records all of them.

## Demonstration, about 4 minutes

1. An employee arrives and turns their head as asked: `ACCESS GRANTED`.
2. An unknown person arrives: refused, and the photo arrives on Telegram.
3. A masked person arrives: critical alert.
4. Lights off: the LED turns on and the employee is still recognised.
5. Someone holds up a photo of the employee: the face is recognised, but access is refused.
6. The laptop tries to disarm the alarm with a wrong password, then with a replayed order: refused.

Before the presentation: register the employees in the room itself, run `doctor`, rehearse twice, and film a
successful run as a backup.

## Known limits

- In simulation, 1 strongly curved photo out of 70 passed the head turn. A curved photo, a 3D mask or a video that turns to the right side may pass the head turn. The photo detector is the
  second barrier, and it is not perfect either.
- One LED lights a face only at short range.
- The hardware list has no electric lock: the screen shows the decision, and the door is simulated.
- AiPi Gate is a teaching prototype. A real datacenter would add a badge or a code, and a guard.

## What was tested before delivery

Without a Raspberry Pi, on public research images. See the [README](../README.md#test-results).
