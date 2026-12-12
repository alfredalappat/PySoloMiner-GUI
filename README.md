# PySoloMiner

A Windows desktop app for solo mining Bitcoin with your CPU.

It is the dashboard version of my [PySoloMiner command-line miner](https://github.com/alfredalappat/Pysolominer). The mining engine is the same `pysolominer.py`, unchanged. You get a window with live statistics instead of a terminal.

- Live hashrate, best difficulty, accepted and rejected shares, uptime and connection status
- Start and Stop buttons
- Saved settings: payout address, pool, worker name and password
- Reconnects by itself if your internet or the pool drops
- Settings and logs are stored in `%USERPROFILE%\.pysolominer\`

## The Bitcoin solo lottery

Solo mining is a lottery ticket. Your computer makes billions of guesses (hashes) hoping to find a valid Bitcoin block. If you find one, you keep the **entire block reward, currently 3.125 BTC plus fees**.


- Use a **solo pool**, for example `stratum.ckpool.org:3333`. You are paid only if you find a block.
- A normal shared pool also works, but it pays by its own rules, and a CPU earns very little there.
- **Double-check your Bitcoin address.** Payments can't be reversed.

## Setup 1: download the ready-made exe

1. Open the **Releases** page of this repository and download `PySoloMiner.exe`.
   The exe is genuine: GitHub builds it automatically from this repository's source code.
2. Double-click it. Windows may warn about an unknown app: click **More info**, then **Run anyway**.
3. Go to **Configuration**, enter your Bitcoin address and the pool (for example `stratum.ckpool.org:3333`), and click **Save**. The worker name is optional, and the password is usually `x`.
4. Go to **Dashboard** and click **Start mining**.

## Setup 2: build it on your own laptop

1. Install Python 3.12 from python.org. Tick "Add python.exe to PATH".
2. Download or clone this repository, open PowerShell inside the folder, and run:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm PySoloMiner.spec
```

3. Your app is the single file `dist\PySoloMiner.exe`.

To try it without building, run `python main.py` instead of the last command.

## Donate

If PySoloMiner is useful to you, or you find a block with it, a small Bitcoin donation is appreciated.

```
bc1qjqmgkuu4qefgwpdq24dvmz60pvjnn7egvc4zke
```

## Open source

The source code is free to read, use and improve. Issues and suggestions are welcome.

