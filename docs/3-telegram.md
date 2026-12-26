# 3. Telegram setup

Time needed: 5 minutes.

## Create the bot

1. In Telegram, search for **@BotFather** (with the blue check mark) and open the chat.
2. Send `/newbot`.
3. Choose a display name, for example `AiPi Gate`.
4. Choose a user name that ends in `bot`, for example `aipigate_door_bot`.
5. BotFather answers with a **token**, such as `1234567890:AAE...`. Copy it.

**The token is a password.** Anyone who has it controls your bot. Never put it in the code, in a screenshot, in the
report or on GitHub. If it leaks, send `/revoke` to @BotFather to get a new one.

## Connect AiPi Gate

On the Pi:

```bash
cd ~/aipi-gate && source .venv/bin/activate
python -m aipigate setup
```

1. Paste the token. Nothing appears while you paste it: this is normal.
2. Open your new bot in Telegram and send it `hello`.
3. Press Enter, then choose your name in the list.

**Check:** the message "AiPi Gate is connected" arrives on your phone.

The command also creates the **remote control password**. Copy it: the laptop needs it to arm or disarm the alarm.
Both secrets are saved in `secrets.json`, which only your user can read and which Git ignores.

## Alert a group

Create a group, add the bot to it, send `/start` in the group, then run `setup` again and choose the group.

## Messages you will receive

| Message | Meaning | Photo |
| --- | --- | --- |
| Unknown person at the door | The face is not registered | Yes |
| CRITICAL: hidden face at the door | Mask, balaclava or face never shown | Yes |
| CRITICAL: possible photo of an employee | The live test failed | Yes |
| TECHNICAL: the camera does not respond | Webcam unplugged or broken | No |
| SECURITY: remote order refused | Someone tried to disarm the alarm | No |

If the Internet is down, alerts wait and are sent later, as long as AiPi Gate keeps running. The journal on the Pi
always records everything.

## Problems

| Message | Solution |
| --- | --- |
| `Unauthorized (code 401)` | The token is wrong. Copy it again from @BotFather |
| `No message received` | Send a message to **your** bot, not to @BotFather, then run `setup` again |
| `chat not found (code 400)` | Run `setup` again and choose the chat |
| `Telegram cannot be reached` | The Pi has no Internet: check the phone hotspot |

Test again at any time: `python -m aipigate telegram-test`

Next: [4. How it works](4-how-it-works.md)
