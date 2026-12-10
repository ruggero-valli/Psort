# Install

Download the installer for your computer from the
[latest release](https://github.com/ruggero-valli/Psort/releases/latest), under **Assets**:

| Computer | File |
|---|---|
| Mac with Apple Silicon (M1 or later), macOS 14 Sonoma or later | `Psort-<version>.dmg` |
| Windows 10 or 11 | `Psort-<version>.msi` |
| Ubuntu 26.04 | `psort_<version>-1.ubuntu-resolute_amd64.deb` |
| Ubuntu 24.04, Linux Mint 22, Pop!_OS 24.04 | `psort_<version>-1.ubuntu-noble_amd64.deb` |
| Ubuntu 22.04, Linux Mint 21, Pop!_OS 22.04 | `psort_<version>-1.ubuntu-jammy_amd64.deb` |
| Any other Linux (Debian, Fedora, Arch, …) | `Psort-<version>-x86_64.flatpak` |

Psort needs about 700 MB of disk: 250 MB for the app, 440 MB for its language models (downloaded the first
time you open a list), and a few tens of MB for your data.

The installers are not signed with an Apple or Microsoft certificate, which costs money every year. So
your computer warns you the first time. These are the steps to get past the warning.

=== "Mac"

    1. Open the `.dmg` and drag **Psort** into **Applications**.
    2. Open Psort from Applications. macOS says it cannot check Psort for malicious software; click **Done**
       (or **OK**).
    3. Open **System Settings → Privacy & Security**, scroll down to "Psort was blocked…" and click
       **Open Anyway**, then confirm with your password.

    From then on Psort opens normally. Intel Macs are not supported yet.

=== "Windows"

    1. Double-click the `.msi`. If Windows shows "Windows protected your PC", click **More info**, then
       **Run anyway**.
    2. Follow the installer. Psort is installed for your user only; no administrator rights are needed.
    3. Start Psort from the Start menu.

=== "Linux"

    **Ubuntu and its derivatives.** Each `.deb` works only on its Ubuntu release (it uses that release's
    Python); `cat /etc/os-release` shows which one you have. In a terminal, in the folder where you downloaded
    the file:

    ```bash
    sudo apt install ./psort_*.deb
    ```

    This also installs the libraries Psort needs (GTK and WebKitGTK). Start Psort from the applications menu,
    or with `psort` in a terminal.

    **Any other distribution: Flatpak.** If Flatpak is not installed yet (it is on Fedora, Linux Mint and
    Pop!_OS), install it with your package manager (`sudo apt install flatpak` on Debian) and add Flathub:

    ```bash
    flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
    ```

    Then, in the folder where you downloaded the file:

    ```bash
    flatpak install --user ./Psort-*.flatpak
    ```

    The first Flatpak install also downloads the GNOME runtime (a few hundred MB, shared with other Flatpak
    apps). Start Psort from the applications menu, or with `flatpak run io.github.ruggero-valli.psort`.

## Updating

When a new version is out, Psort says so on its start screen (you can switch this off in
[Settings](pages.md#settings)). Download the new installer and install it over the old one, as above. Your
data stays where it is; if the new version stores it differently, Psort converts it the first time it starts
and keeps a copy of the old database.

## Uninstalling

- **Mac**: move Psort from Applications to the Bin.
- **Windows**: Settings → Apps → Psort → Uninstall.
- **Flatpak**: `flatpak uninstall io.github.ruggero-valli.psort`.
- **Linux**: `sudo apt remove psort`.

Uninstalling leaves your data in place, in case you reinstall. To remove it too, delete the data folder
([where it is](data.md#where-your-data-is)).
