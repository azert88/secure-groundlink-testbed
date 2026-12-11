# Demo day: guide for the presentation team

How to show the dashboard and the hardware to the jury from **the presenter's laptop**. The developer's PC is not needed on the day. No radio is transmitted live: the demo runs over Wi-Fi, and the radio result is shown as a recorded measurement.

Commands are for Windows PowerShell. Run them in the repository folder unless told otherwise. Pitch text: [`PITCH.md`](PITCH.md).

## 1. What to bring

| Item | Why |
|---|---|
| Presenter's laptop and its charger | runs the dashboard and plays the attacker |
| Raspberry Pi **pib** (satellite) and **pia** (ground station) | send and verify the signed frames |
| **Two 5 V / 3 A USB-C power supplies**, one power strip | until now the Pis were powered from the developer's PC |
| Phone with the hotspot, its charger, **mobile data on** | the Pis have no clock battery: they get the time from the internet |
| Two Plutos, one SMA cable | shown to the jury, not used live |
| USB stick with this guide, the report PDF and a screen recording of one good rehearsal | last fallback |

Hotspot: name `Tsyp-demo supcom`, WPA2-Personal, 2.4 GHz. The Pis only join this name with the password they already know. Another phone works if it uses **the same name and the same password**. The password is not in this public repository: get it from the team.

## 2. Prepare the presenter's laptop (at least one day before, good internet)

**2.1 Install** [Git](https://git-scm.com/download/win) and [Python 3.12](https://www.python.org/downloads/) (64-bit; 3.11 to 3.14 work). Close and reopen PowerShell, then:
```powershell
cd $HOME
git clone -b final https://github.com/azert88/secure-groundlink-testbed.git
cd secure-groundlink-testbed
py -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

**2.2 Check without the hardware:**
```powershell
.venv\Scripts\python -m demo.mission --offline
```
Open http://127.0.0.1:8766/ : the Earth appears, with the badge RECORDED and `models lock verified`. Pick a recorded session and play it. Stop with Ctrl+C.

**2.3 Create this laptop's own ssh key.** Press Enter at every question (no passphrase: the dashboard cannot type one). If it says the key already exists, answer `n` and keep the old one.
```powershell
ssh-keygen -t ed25519
Get-Content $HOME\.ssh\id_ed25519.pub
```
The second command prints **one line**: the public key. Send that line to the developer. Never send the file without `.pub`.

**2.4 The developer authorises it** (once, from the PC that already has access, Pis on). Paste the line between the quotes:
```powershell
$k = 'ssh-ed25519 AAAA... the line received'
ssh pia@medayouba.local "echo '$k' >> ~/.ssh/authorized_keys"
ssh pib@medayoubb.local "echo '$k' >> ~/.ssh/authorized_keys"
```

**2.5 Open the firewall** on the presenter's laptop. PowerShell **as administrator**, once:
```powershell
New-NetFirewallRule -DisplayName "gl relay UDP 5600" -Direction Inbound -Protocol UDP -LocalPort 5600 -Action Allow
```

**2.6 First contact.** Laptop and Pis on the hotspot. Answer `yes` to the question about the host:
```powershell
ssh pia@medayouba.local hostname
ssh pib@medayoubb.local hostname
```
Run both a second time: they must answer **without any question and without a password**.

**2.7 Full rehearsal** of sections 3 and 4 with the developer's PC **switched off**. Do it at least twice. Also test STOP once **in the middle of a pass** (click `none`, wait until frames move, press STOP): this has not been tested on the Pis yet.

## 3. On the day: start (15 minutes before)

1. Phone: hotspot on, mobile data on, screen on, charger plugged in.
2. Power both Pis. Wait 2 minutes. Connect the laptop to the hotspot.
3. Check the Pis and their clocks:
   ```powershell
   ssh pia@medayouba.local "date -u; timedatectl show -p NTPSynchronized; hostname -I"
   ssh pib@medayoubb.local "date -u; timedatectl show -p NTPSynchronized"
   ```
   Both must say `NTPSynchronized=yes`. Otherwise every frame can be rejected as `stale`: check mobile data and wait.
4. Note the two addresses; **they change with each hotspot**:
   - `<PIA_IP>`: the last line printed by pia above. If there are several addresses, do **not** take 192.168.2.10 (that is the Pluto's USB link).
   - `<PC_IP>`: run `ipconfig`, read "IPv4 Address" under Wi-Fi.
5. Start the dashboard with those two addresses, and **leave this window open**:
   ```powershell
   cd $HOME\secure-groundlink-testbed
   .venv\Scripts\python -m demo.mission --remote-dir '~/gl_net' --pia-ip <PIA_IP> --pc-ip <PC_IP>
   ```
   Wait about 12 seconds for the address to be printed.
6. Open http://127.0.0.1:8766/ . Wait for the badge **LIVE**, two green dots (pia, pib) and `models lock verified`.
7. Click **none** once as a warm-up. Open the **Pass** tab: 16 accepted, `as expected`, log integrity `verified`. If the warm-up fails, run it once more.

`~/gl_net` is a network-only copy of the code: it contains no transmission program. **Do not touch ARM or TRANSMIT.**

## 4. The demonstration (about 2 minutes)

Keep the **Pass** tab visible. Each pass takes about 30 seconds; wait for the result before the next click.

| Click | Say | The jury sees |
|---|---|---|
| **replay** | "The attacker is this laptop, between the satellite and the station. It records three frames and sends them again." | 16 accepted, 3 rejected `replay` |
| **modify** | "Now it changes one byte in a frame. The signature no longer matches." | 16 accepted, 1 rejected `bad_tag` |
| **oldpass** | "Now it replays a whole earlier pass. Every signature is genuine, but the pass number is old." | 16 accepted, 16 rejected `rollback` |

If there is time, **drop**: the attacker deletes two frames; the station accepts the rest and reports 2 missing. That is an attack we can notice, not prevent.

Close with: "Every decision is written to a log that cannot be edited without the key. The page checks it after each pass: verified."

Keep `oldpass` after another pass: it needs one to replay.

**What is real and what is drawn.** Real: the two Raspberry Pis, the signed frames, the attacks, the verdicts and the times. Drawn: the Earth, the orbit and the speed of the pulses. Say it before someone asks.

## 5. The hardware (about 1 minute)

Put on the table: pib + Pluto A (satellite), the SMA cable, pia + Pluto B (station), then the laptop (attacker).

- "This Pi plays the satellite and this one the ground station. The laptop sits between them and attacks."
- "The Plutos are software radios. On 11 December we sent 16 signed frames from one to the other through this cable: 16 were accepted. The same recording presented again was rejected 16 times out of 16."
- "Today you see the same signature check live over Wi-Fi. The radio result is recorded."

Limits to state honestly: one clean radio pass, no attack sent by radio, verification after the capture and not in real time. Source: [`BENCH_LOG.md`](BENCH_LOG.md), Milestone 2.

**Rules at the table:** never connect an antenna, never transmit, do not swap cables. The protection of the receiver is in software only.

## 6. If something goes wrong

| On screen | Do this |
|---|---|
| `UNEXPECTED`, with a note that frames were lost | Say: "A frame was lost on the Wi-Fi; the page does not hide it." Click the same scenario again. Two of the first seven passes were not as expected |
| `pia gave no pass summary` | Click the scenario again |
| `stale` rejections | A Pi clock is wrong: step 3 of section 3 |
| A dot is red, or `unreachable` | Laptop or Pi not on the hotspot. Reconnect, wait 30 seconds |
| `the relay did not start` / UDP port 5600 in use | Another dashboard window is open: close it with Ctrl+C |
| `ssh` asks for a password | Section 2.4 was not done for this laptop |
| Nothing arrives on pia, no error | Firewall (section 2.5), or a wrong `<PC_IP>` / `<PIA_IP>` |
| A pass is stuck | Press **STOP** (Esc), then run it again |
| `STOP NOT CONFIRMED` | Press STOP again. If it stays, restart the Pi named in the message |

**Do not repair in front of the jury for more than 20 seconds.** Switch to the fallback:

- **Plan B, no Pis and no Wi-Fi:** Ctrl+C, then
  ```powershell
  .venv\Scripts\python -m demo.mission --offline
  ```
  Same page, badge RECORDED. Say "this is a recorded session".
- **Plan C:** `.venv\Scripts\python -m bench.demo_link --sim` (all attacks in the terminal, 15 seconds).
- **Plan D:** the screen recording on the USB stick.

Prepare plan B before going on stage by typing the command in a second PowerShell window, without running it.

## 7. After the demonstration

Ctrl+C in the dashboard window. Then, before unplugging each Pi:
```powershell
ssh -t pia@medayouba.local sudo poweroff
ssh -t pib@medayoubb.local sudo poweroff
```

## 8. Final checklist

- [ ] Rehearsed twice on the presenter's laptop, **developer's PC switched off**
- [ ] STOP tested in the middle of a pass
- [ ] Both `ssh` commands answer without a password
- [ ] Hotspot password known by two people; phone and charger packed
- [ ] Two USB-C power supplies and a power strip packed
- [ ] Plan B tested with Wi-Fi switched off
- [ ] Screen recording and report PDF on the USB stick
- [ ] Everyone knows: no antenna, no ARM, no TRANSMIT
