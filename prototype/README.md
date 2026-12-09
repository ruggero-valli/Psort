# Psort Hello: packaging prototype (R1)

A window showing a page served by a local server in the same process. It tests installing and starting
Psort on each OS, not Psort itself.

## Get the installer
From the GitHub Actions run of `R1 packaging prototype`: *Artifacts* → `psort-hello-macOS` / `psort-hello-Windows`
(a zip with the `.dmg` / `.msi`). Download it with the browser, as a friend would, so the OS treats it as a
file from the internet.

## Install
- **Mac:** open the `.dmg`, drag *Psort Hello* to Applications, double-click it. macOS refuses (unsigned app).
  On macOS 15 or later: System Settings → Privacy & Security → *Open Anyway*. On older versions: right-click → Open.
- **Windows:** double-click the `.msi`. If SmartScreen appears: *More info* → *Run anyway*. Start *Psort Hello*
  from the Start menu.

## Checklist (note the answers for each OS)
1. Which warnings appeared, and what did you click?
2. Does the window open, and how long does it take?
3. Does it say "Server reached. Start number 1", with a table below it? Copy the table.
4. Do the link and the button both open astro-ph/new in your usual browser, not inside the window?
5. Close the window: is the app gone (Activity Monitor / Task Manager)?
6. Open it again: is the start number now 2?

## If something fails
- **Mac:** run `"/Applications/Psort Hello.app/Contents/MacOS/Psort Hello"` in Terminal and copy the output.
- **Windows:** copy `%LOCALAPPDATA%\psort-hello\log.txt`.
- **Both:** `--selftest` (Terminal / `cmd`) checks the window and server without clicking. The result is in
  `selftest.txt` in the data folder (`~/Library/Application Support/psort-hello`, `%LOCALAPPDATA%\psort-hello`).
