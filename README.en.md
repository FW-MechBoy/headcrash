<p align="center"><a href="README.md"><img alt="Español" src="https://img.shields.io/badge/Espa%C3%B1ol-1B2233?style=for-the-badge"></a> <a href="README.en.md"><img alt="English" src="https://img.shields.io/badge/English-FF5224?style=for-the-badge"></a></p>

<p align="center"><img src="docs/capturas/ventana.en.webp" alt="The Headcrash window says 4,312 photos: the drive is a city at night, and the part with no other copy has collapsed"></p>

<h1 align="center">Headcrash</h1>

<p align="center">
  <a href="https://github.com/FW-MechBoy/headcrash/actions/workflows/pruebas.yml"><img alt="Tests" src="https://github.com/FW-MechBoy/headcrash/actions/workflows/pruebas.yml/badge.svg"></a>
  <a href="https://www.python.org/downloads/"><img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-C43A14"></a>
  <a href="#install-it-on-windows"><img alt="Windows and Linux" src="https://img.shields.io/badge/Windows%20and%20Linux-C43A14"></a>
  <a href="LICENSE"><img alt="MIT license" src="https://img.shields.io/badge/License-MIT-C43A14"></a>
</p>

Drives die without warning. Headcrash looks at yours and answers one question: **if it dies today, what do you lose?** Photos, documents, databases and Git projects that are not copied anywhere else, with the folder where each one is.

The name comes from *head crash*: when the head of a hard drive touches the platter and scratches it.

It is free, open source, and needs no accounts or keys. It only reads: it copies and changes nothing, and your data never leaves your machine.

## How to use it

Pick a drive. It is drawn as a spinning city, and if you would lose something, that part collapses. Each file ends up in one of three groups:

- **Only here.** I found no other copy: it goes with the drive.
- **Copied elsewhere.** The same file is on another drive, it is already in the cloud, or it is a Git project with everything pushed.
- **Could not confirm.** It is in a synced folder, but nothing confirms it finished uploading.

Two folders on the same drive do not count as a copy. Neither do C: and D: if they are the same physical drive, nor a virtual disk (VHD) whose file is on it, nor a network folder shared by this same PC.

<img src="docs/capturas/donde.en.webp" alt="The folders with what would be lost, the size of each one, and the Git projects not pushed">

## Install it on Windows

1. Download the [ZIP](https://github.com/FW-MechBoy/headcrash/archive/refs/heads/main.zip) and extract all of it.
2. Double-click `instalar.cmd`. It doesn't ask for administrator permission: it installs for your user only. Since you downloaded it from the internet, Windows may ask you to confirm.

You don't need Python: the installer downloads the official one from python.org (11 MB), checks that it is the right file and uses it only for this. Then search for **Headcrash** in the Start menu. To remove it: Installed apps, or `instalar.cmd -Quitar`.

You also get the `headcrash` command, which opens the same window.

## Install it on Linux

```
git clone https://github.com/FW-MechBoy/headcrash.git
sudo sh headcrash/instalar.sh
```

Then type `headcrash`. On a desktop it opens in your browser; on a server, in the terminal. It uses the system Python, 3.9 or newer. To remove it: `sudo sh /opt/headcrash/instalar.sh --remove`.

## Try it without installing

With [Python 3.9](https://www.python.org/downloads/) or newer, from the project folder:

```
python -m headcrash
```

There are no libraries to install. On Linux the command is usually `python3`. It uses the system language; choose with `--lang es` or `--lang en`, and the window has a button for it.

## On a Linux server

Without a desktop, the answer shows in the terminal, over SSH too:

```
headcrash --console
```

The arrows pick one, ENTER checks it and E changes the language.

<img src="docs/capturas/consola.en.png" alt="The same city drawn in a terminal, with what would be lost in large letters">

Or ask directly and get the answer as text. This works on Windows too:

```
headcrash C:
headcrash /home
headcrash C: --list > no-copy.txt
```

The last one saves the full list, one file per line.

## Where it looks for copies

| Where | How it checks |
| --- | --- |
| Other connected drives, USB sticks and network folders | Compares size and content, even under another name. On the network it searches for up to a minute per folder |
| OneDrive and other clouds built into Windows | Windows records, file by file, whether it was uploaded |
| Dropbox, Google Drive, Nextcloud and Syncthing | Recognizes the folder. If the system does not confirm the upload, it stays as “could not confirm” |
| Git | Everything is on a server or another drive: no pending commits, uncommitted changes or stashes |
| Backup programs such as File History, Veeam, restic or Borg | Tells you it found them. It can't look inside |

It works on Windows 10, 11 and Server 2016 onwards, and on Linux with Python 3.9 or newer. Tested on Windows 11, Ubuntu 26.04, Debian 12, Fedora 42 and Arch.

## What it can't guarantee

- **“Copied elsewhere” is not a backup.** A synced folder also syncs what you delete.
- **It can't see what is only on the web**, like Google Photos or iCloud, or a drive that is not plugged in.
- **Inside a virtual machine it can't see the real drives.** Two separate drives there may be the same one underneath.
- **If it can't tell where a virtual disk is stored, it doesn't list it** or count it as a copy.
- **It can't see which drive is behind another computer's network folder.** If that computer is a virtual machine running on this PC, it counts as a different one.
- **A running database needs its own backup.** It tells you where the database is, not whether the backup works.
- **To be fast it compares the start, the middle and the end of each file**, not all of it.
- **What your user can't open is not counted**, and it tells you how many folders that was.

## Development

The structure, the tests and the rules are in [docs/desarrollo.md](docs/desarrollo.md), in Spanish.

## Who made it

[FW-MechBoy](https://github.com/FW-MechBoy). If it helped you or you found a bug, message me on [LinkedIn](https://www.linkedin.com/in/landradeit).

## License

Free for any use, including at work: [MIT](LICENSE).
