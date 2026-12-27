# 2. Software installation

Time needed: about 40 minutes, mostly downloads.

## Step 1: prepare the microSD card

1. On the laptop, install [Raspberry Pi Imager](https://www.raspberrypi.com/software/). Everything on the card will be erased.
2. Choose Raspberry Pi 4, then **Raspberry Pi OS (64-bit)**, then your card.
3. In the settings, choose a user name, a password and the Wi-Fi of the phone hotspot, and enable SSH.
4. Write the card, put it in the Pi and plug the Pi in.

**Check:** from the laptop, on the same hotspot, `ssh USER@raspberrypi.local` works.
If the name is not found, look for the address of the Pi in the hotspot settings of the phone.

> If the Pi does not see the hotspot, set the phone to the 2.4 GHz band ("Maximize compatibility" on iPhone).

## Step 2: test the webcam first

Plug the webcam into the Pi, then:

```bash
lsusb
sudo apt update && sudo apt install -y v4l-utils fswebcam
v4l2-ctl --list-devices
fswebcam -r 1280x720 --no-banner test.jpg
```

**Check:** `test.jpg` shows a clear image. If not, see [Problems](#problems).

## Step 3: install AiPi Gate

```bash
git clone https://github.com/0x6Ey3s/aipi-gate.git
cd aipi-gate
bash scripts/install.sh
sudo reboot
```

Without Git, copy the zip from the laptop: `scp aipi-gate.zip USER@raspberrypi.local:`, then
`unzip aipi-gate.zip` on the Pi.

**Check:** the message `Installation finished` appears, with no error above it.

After each new connection, go back into the project:

```bash
cd ~/aipi-gate && source .venv/bin/activate
```

## Step 4: connect Telegram

Follow [3. Telegram setup](3-telegram.md).

## Step 5: wire the sensors

Follow [1. Hardware setup](1-hardware.md), then check everything:

```bash
python -m aipigate doctor
```

The LED must blink 3 times. Every line must say `OK`, except `Employees`, which comes next.

Tune the light sensor with `python -m aipigate light`: cover the LDR with a finger. It must say `DARK` when covered
and `BRIGHT` in the lit room. If not, see [Problems](#problems).

## Step 6: register the employees

Each person must agree in writing first.

```bash
python -m aipigate enroll Ahmed
```

Stand where visitors will stand, in the light of the demonstration, and follow the instructions. For better results
at night, switch the room light off and add samples with the LED:

```bash
python -m aipigate enroll Ahmed --add --night
```

**Check:** the live score is well above the minimum. If it is low, read
[Tuning](5-tests-and-demo.md#tuning).

## Step 7: start the door

```bash
hostname -I                  # shows the address of the Pi, for example 192.168.43.20
python -m aipigate run
```

On the laptop, open `http://192.168.43.20:8080` in full screen (F11). This is the screen of the visitor.
The page of the guard is `http://192.168.43.20:8080/control`.
Stop AiPi Gate with Ctrl+C.

To start it automatically when the Pi is switched on: `bash scripts/install_service.sh`.

## Problems

| Problem | Solution |
| --- | --- |
| `Raspberry Pi OS 64-bit is required` | Write the card again and choose the 64-bit system |
| `Camera: no image` | Change the USB port. Run `ls /dev/video*`. If the webcam is not `video0`, set `source` in `config.toml` |
| `Camera: Too slow` | Add light. Then try `width = 640` and `height = 480` |
| Webcam not recognised at all | Use an Android phone with an IP camera app and `source = "http://PHONE_ADDRESS:8080/video"` |
| `GPIO not available` | Another AiPi Gate is running: `sudo systemctl stop aipigate`, or close the other terminal |
| `Power: too weak` | Use a 5 V 3 A supply and a short cable |
| Left and right are swapped | Set `mirrored = true` in `config.toml`. Check with `python -m aipigate live-check` |
| Always `DARK` or always `BRIGHT` | Check the wires of the LDR and its resistor. With a capacitor, change `dark_below` |
| The PIR broke before the presentation | `python -m aipigate run --keyboard`: Enter replaces motion |
| The screen page does not open | The laptop must be on the same hotspot as the Pi |

Next: [3. Telegram setup](3-telegram.md)
