# Install

Download the installer for your computer from the
[latest release](https://github.com/ruggero-valli/Zenith/releases/latest), under **Assets**:

| Computer | File |
|---|---|
| Mac with Apple Silicon (M1 or later), macOS 14 Sonoma or later | `Zenith-<version>-macOS.dmg` |
| Windows 10 or 11 | `Zenith-<version>-Windows.msi` |
| Ubuntu 26.04 | `zenith-papers_<version>-1.ubuntu-26.04_amd64.deb` |
| Ubuntu 24.04, Linux Mint 22, Pop!_OS 24.04 | `zenith-papers_<version>-1.ubuntu-24.04_amd64.deb` |
| Ubuntu 22.04, Linux Mint 21, Pop!_OS 22.04 | `zenith-papers_<version>-1.ubuntu-22.04_amd64.deb` |
| Any other Linux (Debian, Fedora, Arch, …) | `Zenith-<version>-Linux-x86_64.flatpak` |

Zenith needs about 450 MB of disk: 165 MB for the app, 270 MB for its language models (downloaded the first
time you open a list), and a few tens of MB for your data.

The installers are not signed with an Apple or Microsoft certificate. So
your computer warns you the first time. These are the steps to get past the warning.

=== Mac

1. Open the `.dmg` and drag **Zenith** into **Applications**.
2. Open Zenith from Applications. macOS says it cannot check Zenith for malicious software; click **Done** (or **OK**).
3. Open **System Settings → Privacy & Security**, scroll down to "Zenith was blocked…" and click **Open Anyway**, then confirm with your password.

From then on Zenith opens normally. Intel Macs are not supported yet.

=== Windows

1. Double-click the `.msi`. If Windows shows "Windows protected your PC", click **More info**, then **Run anyway**.
2. Follow the installer. Zenith is installed for your user only; no administrator rights are needed.
3. Start Zenith from the Start menu.

=== Linux

**Ubuntu and its derivatives.** In a terminal, in the folder where you downloaded
    the file:

```bash
sudo apt install ./zenith-papers_*.deb
```

This also installs the libraries Zenith needs (GTK and WebKitGTK). Start Zenith from the applications menu,
or with `zenith-papers` in a terminal.

**Any other distribution: Flatpak.** If Flatpak is not installed yet (it is on Fedora, Linux Mint and
Pop!_OS), install it with your package manager (`sudo apt install flatpak` on Debian) and add Flathub:

```bash
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
```

Then, in the folder where you downloaded the file:

```bash
flatpak install --user ./Zenith-*.flatpak
```

The first Flatpak install also downloads the GNOME runtime (a few hundred MB, shared with other Flatpak
apps). Start Zenith from the applications menu, or with `flatpak run com.ruggerovalli.zenith-papers`.

## Updating

When a new version is out, Zenith says so on its start screen (you can switch this off in
[Settings](pages.md#settings)). Download the new installer and install it over the old one, as above. Your
data stays where it is; if the new version stores it differently, Zenith converts it the first time it starts
and keeps a [copy of the old database](data.md#copies-of-the-database) in the data folder.

## Uninstalling

- **Mac**: move Zenith from Applications to the Bin.
- **Windows**: Settings → Apps → Zenith → Uninstall.
- **Flatpak**: `flatpak uninstall com.ruggerovalli.zenith-papers`.
- **Linux**: `sudo apt remove zenith-papers`.

Uninstalling leaves your data in place, in case you reinstall. To remove it too, delete the data folder
([where it is](data.md#where-your-data-is)).
