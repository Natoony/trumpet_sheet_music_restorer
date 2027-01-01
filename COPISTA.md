# The copista reader

copista reads the notes on a scanned page. It is more accurate and faster than oemer. The app uses it when it is set
up, and uses oemer when it is not, or when copista finds no notes on a page.

It is made by [KobiMusic](https://github.com/kobimusic/copisteria) and is under the Apache License 2.0. That license
asks for a credit and a link to the repository in any work that uses it.

## Set it up

It needs Python 3.12 or newer, git, and about 1.4 GB of disk space. Run these commands in the folder that holds
`restore_score.py`. They put it in its own environment, `copista-venv`, apart from the app's packages.

On Windows:

```powershell
py -3.14 -m venv copista-venv
copista-venv\Scripts\python -m pip install torch==2.16.0 torchvision --index-url https://download.pytorch.org/whl/cpu
copista-venv\Scripts\python -m pip install -e "git+https://github.com/kobimusic/copisteria@9d7583ff83e365b189eca52ba8d162a53f3ed848#egg=copisteria"
```

On Linux, use `python3 -m venv copista-venv` and `copista-venv/bin/python` instead.

The first scan downloads the two model files (124 MB) and checks them against known checksums. To keep the
environment somewhere else, set `COPISTA_VENV` to its folder.

## What it does not do

- When two notes sound together, only the top one is kept.
- When the number over a long rest is not clear, the rest is written as one bar and reported.
- Rehearsal marks are read when they are a number or a single letter in a box. Circled marks, and ones such as AA or A1,
  are left out.
- The tempo, the composer's name and other words on the page are not read.
