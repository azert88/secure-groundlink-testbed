# Demo day: signed link over a phone hotspot (no radio)

Signed link pib (satellite) -> PC (relay / attacker) -> pia (station) over UDP with `bench/link_net.py`. Nothing is transmitted by radio. Rehearsed on 2026-12-10 (`docs/BENCH_LOG.md`, decision P2-51).

## 0. After updating to the `security-hardening` branch (do this the day before)
The receiver is stricter than the one rehearsed on 2026-12-10, and **this version has not run on the Pis yet**.
- Update the code on pib, pia and the PC together: an old sender is rejected as `stale`.
- Both Pi clocks within 5 minutes of each other (`timedatectl` shows synchronised; the hotspot needs internet).
- On pia, move the old log aside (it has no integrity chain): `mv out/bench_link/pia_rx.jsonl out/bench_link/pia_rx.old.jsonl`
- If the receiver says its replay state is missing, start it once with `--init-state`.
- To show the log cannot be edited, after a pass: `python3 -m trust.provlog out/bench_link/pia_rx.jsonl --key keys/private/link_bench.key`
- Then rehearse all five scenarios of section 4.

## 1. Phone hotspot
- Name: `Tsyp-demo supcom` (the Pis also know `tsyp-demo supcom`; the case does not matter).
- Security WPA2-Personal, band 2.4 GHz, keep the phone screen on.
- The password is **not** in this repository: ask the phone's owner.

## 2. SSH to the Pis (from the PC)
```
ssh pia@medayouba.local
ssh pib@medayoubb.local
```
If `.local` names do not resolve, use the addresses from step 3 (or the phone's list of connected devices).

## 3. IPv4 addresses
- On each Pi: `hostname -I`
- On the PC: `ipconfig` (the adapter connected to the hotspot)

Write down `<PIA_IP>` and `<PC_IP>`; they change with each hotspot.

## 4. Run the link (in this order)
1. **pia** (station, keep it running; Ctrl-C to stop):
   ```
   cd ~/gl && python3 -m bench.link_net recv --port-pia 5601
   ```
2. **PC** (relay, once per pass; stops by itself at the end of the pass):
   ```
   .venv\Scripts\python -m bench.link_net relay --scenario none --pia-ip <PIA_IP> --port-pc 5600 --port-pia 5601
   ```
   Scenarios: `none`, `replay`, `modify`, `drop`, `oldpass` (`oldpass` needs one earlier pass through the relay).
3. **pib** (satellite, after the relay is waiting; about 20 s):
   ```
   cd ~/gl && python3 -m bench.link_net send --pc-ip <PC_IP> --port-pc 5600
   ```
Both Pis need the same `keys/private/link_bench.key` (32 bytes, already in place since 2026-12-10); the commands refuse to start otherwise. Expected on pia: `none` 16 accepted; `replay` 3 replay; `modify` 1 bad_tag and 16 accepted; `drop` 2 missing; `oldpass` 16 rollback.

## 5. Windows firewall (once, PowerShell as administrator)
```
New-NetFirewallRule -DisplayName "gl relay UDP 5600" -Direction Inbound -Protocol UDP -LocalPort 5600 -Action Allow
```

## 5b. One screen for all of section 4: Mission control (P2-62) [all five scenarios run on the Pis on 2026-12-11; `modify` to repeat, its modified copy never reached pia]
After steps 1-3 (and 5), on the PC:
```
.venv\Scripts\python -m demo.mission --pia pia@medayouba.local --pib pib@medayoubb.local --pia-ip <PIA_IP> --pc-ip <PC_IP>
```
then open http://127.0.0.1:8766/?present=1. Add `--remote-dir '~/gl_net'` for the network-only copy installed on both Pis on 2026-12-11 (current `bench/link_net.py` and `trust/`, keys and replay state linked to `~/gl`; no TX program in it); the `trust/` code in `~/gl` is older and has no `provlog`. The start takes about 12 s (name lookup). The page starts `link_net recv` on pia if none runs (the first run still needs `--init-state` by hand), runs the relay on the PC and the sender on pib for the scenario clicked, and checks pia's log chain after each pass. The ssh keys must already work without a password (`ssh pia@medayouba.local true`). If the page cannot reach the Pis it switches to RECORDED (replays only). Esc = STOP.

## 6. Plan B: the hotspot does not work
Show the recorded network session (2026-12-10, bench LAN) in the demo UI, on the PC alone:
```
.venv\Scripts\python -m demo.server
```
then open http://127.0.0.1:8765/?present=1&session=link_net_2026-12-10T154843Z.json
