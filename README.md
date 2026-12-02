# Wypas

Wypas is an open-source 2D isometric MMORPG platform. The game server handles combat, quests,
housing, guilds, and a player-driven economy. Play in a browser with the WebAssembly client or
install the desktop client. [Play Wypas](https://wypas.eu/)

## Desktop downloads

These links always fetch the newest release on the [Releases](https://github.com/codefatherllc/wypas/releases) page. Releases v0.3.22 and older are the retired classic client, which cannot enter the game: while the newest release is v0.3.22, the new desktop client is not published yet, so play in the browser at [wypas.eu](https://wypas.eu/). The steps below are for the new client.

| Platform | Download | Requirements |
| --- | --- | --- |
| Windows | [Windows installer](https://github.com/codefatherllc/wypas/releases/latest/download/wypas-setup.exe) | 64-bit Windows, OpenGL 2.1 or later |
| macOS | [macOS disk image](https://github.com/codefatherllc/wypas/releases/latest/download/wypas-setup.dmg) | Apple silicon, macOS 13.3 or later |
| Linux | [Linux AppImage](https://github.com/codefatherllc/wypas/releases/latest/download/wypas.AppImage) | x86-64 Ubuntu 22.04 or newer or equivalent (glibc 2.35 or later), X11 or XWayland, OpenGL 2.1 or later |

On first launch, the client downloads the appearance data for the game. Keep the client open and connected to the internet until the download finishes. Download the latest installer when a new version is available.

1. **Windows.** Run the installer for your Windows account and open **Wypas Client** from the Start menu or desktop. The installer is unsigned. If SmartScreen shows an unrecognized app warning, verify that you downloaded it from the official release above before choosing **More info → Run anyway** if available. If Windows 11 Smart App Control blocks the installer, there is no per-app override. [Microsoft SmartScreen help](https://learn.microsoft.com/windows/apps/package-and-deploy/smartscreen-reputation)
2. **macOS.** Open the disk image, drag **Wypas Client** to **Applications**, eject the image, and open the installed app. The app is ad-hoc signed and lacks Apple notarization. If Gatekeeper blocks it, verify the download, then use **System Settings → Privacy & Security → Open Anyway** and confirm. [Apple Gatekeeper help](https://support.apple.com/en-us/102445)
3. **Linux.** In the download directory, run `chmod +x wypas.AppImage`, then `./wypas.AppImage`. The AppImage embeds the FUSE library. Mounting needs a setuid-root `fusermount3` or `fusermount` on your PATH, provided by the `fuse3` or `fuse` package. If mounting is unavailable, run `./wypas.AppImage --appimage-extract-and-run`. [AppImage runtime documentation](https://github.com/AppImage/type2-runtime/blob/20251108/README.md)

The classic client (v0.3.22 and older) has been retired. It displays a retirement notice and cannot enter the game. The new client's Windows installer places **Wypas Client** beside any classic installation and leaves its player data in place. Uninstalling Wypas Client keeps settings and the appearance cache in `%LOCALAPPDATA%\Wypas-prod`.

Each new client release also includes portable archives and `checksums.txt`. Extract the whole archive before starting the portable client. Use `launch.cmd` on Windows, **Wypas Client.app** on macOS, or `launch` on Linux.

## Make a release

1. Use the version tag that `wypas-framework` has on the commit to be released. Dispatch its production `staging-desktop.yml` workflow from that commit with the same commit as `framework_revision` and the same tag as `release_version` for all three platforms. The public release uses that tag in `wypas`. Use `-rc.N` labels for rehearsals.
2. Open **Actions → Package & Release → Run workflow** and enter `tag` and `framework_run`. Enter `windows_run`, `macos_run`, or `linux_run` to select an individual production build for that platform. For a rehearsal, `source_url` can point to an HTTPS directory on `wypas.eu` with the original archives and checksum lists. Explicit platform run IDs take precedence over that URL. To rehearse selected platforms, supply only their run IDs and leave both common sources blank. Each bundle must match the requested tag.
3. Run with `publish` off to build the installers, check their startup, and download the run artifacts. If a built installer fails its start check, the run keeps it in an `unverified-client-installers-*` artifact for diagnosis. Run from `main` with `publish` on and private framework run IDs to publish. After all three platform checks pass, the release job uploads the installers, portable archives, and SHA-256 list to a draft, verifies the assets, and publishes it. Use `prerelease` for a prerelease tag so that the stable release stays latest.

### Package a bundle locally

Put the original archive and its platform's `SHA256SUMS-*` file in the current directory. Replace `TAG` with the version in the archive filename. Each command writes the installer and portable archive to `output` by default.

| Platform | Tools | Command |
| --- | --- | --- |
| Windows | PowerShell 7, Python 3, Inno Setup 6 | `pwsh -File <repo>/packaging/windows/package.ps1 -Tag TAG` |
| macOS | Python 3, `codesign`, `hdiutil` | `<repo>/packaging/macos/package-dmg.sh TAG` |
| Linux | x86-64 or arm64 Linux, Python 3 with tar extraction filters, curl | `<repo>/packaging/linux/package.sh TAG` |

## License

Each component is licensed independently. See the license in the component repository.
