"""Start the installer entry point with a fresh profile and check client startup."""

import argparse
import contextlib
import os
from pathlib import Path
import plistlib
import re
import signal
import subprocess
import sys
import time


def startup_messages(log, require_runtime_init):
    mounted = re.search(r"^Mounted (?:explicit asset root|bundle runtime) at .*", log, re.MULTILINE)
    download = re.search(r"^Downloading active appearance release (\S+)", log, re.MULTILINE)
    if not (mounted and download):
        return None
    release = re.escape(download[1])
    activated = re.search(rf"^Activated cached appearance release '{release}' namespace \d+",
                          log, re.MULTILINE)
    using = re.search(rf"^Using pre-activated appearance release {release} namespace \d+",
                      log, re.MULTILINE)
    if not (activated and using and mounted.start() < download.start() < activated.start() < using.start()):
        return None

    messages = [mounted, download, activated, using]
    if require_runtime_init:
        initialized = re.search(r"^Runtime init finished$", log, re.MULTILINE)
        if initialized is None or initialized.start() <= using.start():
            return None
        messages.append(initialized)
    return [message[0] for message in messages]


def wait_for_start(process, log_path, require_runtime_init):
    deadline = time.monotonic() + 300
    stable_at = None
    while True:
        log = log_path.read_text(encoding="utf-8", errors="replace")
        if "FATAL ERROR" in log:
            raise RuntimeError("The client logged FATAL ERROR")
        if process.poll() is not None:
            raise RuntimeError(f"The client exited with status {process.returncode}")
        now = time.monotonic()
        if stable_at is not None:
            if now >= stable_at:
                print("Client remained running for 20 seconds after activation")
                return
        elif now >= deadline:
            raise RuntimeError("Client startup did not complete within five minutes")
        elif messages := startup_messages(log, require_runtime_init):
            print("\n".join(messages), flush=True)
            stable_at = now + 20
        time.sleep(1)


def smoke(platform, target, scratch, windows_long_profile=False):
    scratch.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    # The Windows client stages deep appearance paths under LOCALAPPDATA.
    profile = scratch / ("p" if platform == "windows" else "profile")
    if windows_long_profile:
        # A 150-unit LOCALAPPDATA test awaits extended-length paths in the client.
        prefix = "Łódź-"
        write_directory = scratch / prefix / "Wypas-prod"
        write_directory_units = 100
        padding = write_directory_units - len(str(write_directory).encode("utf-16-le")) // 2
        if padding < 0:
            raise ValueError(f"Scratch directory is too long for a {write_directory_units}-unit write directory")
        profile = scratch / (prefix + "x" * padding)
        print(f"Testing a {write_directory_units} UTF-16 unit write directory with Polish letters", flush=True)
    profile.mkdir()
    cwd = scratch
    command = [str(target)]
    if platform == "macos":
        # Finder starts the executable declared in Info.plist without arguments.
        contents = target / "Contents"
        with (contents / "Info.plist").open("rb") as stream:
            executable = plistlib.load(stream)["CFBundleExecutable"]
        command = [str(contents / "MacOS" / executable)]
        env["CFFIXED_USER_HOME"] = str(profile)
        if software_opengl := env.get("WYPAS_SMOKE_OPENGL"):
            if executable == "wypas-client":
                env["DYLD_INSERT_LIBRARIES"] = software_opengl
            else:
                env["BASH_ENV"] = env.pop("WYPAS_SMOKE_BASH_ENV")
    if platform == "windows":
        # Preserve the arguments exactly as recorded in the installed .lnk.
        command = f'"{target}" {env.pop("WYPAS_SHORTCUT_ARGS")}'
        cwd = Path(env.pop("WYPAS_SHORTCUT_CWD"))
        roaming = profile / "roaming"
        roaming.mkdir()
        env["APPDATA"] = str(roaming)
        env["LOCALAPPDATA"] = str(profile)
    else:
        env["HOME"] = str(profile)
        env["XDG_CACHE_HOME"] = str(profile / ".cache")
        env["XDG_CONFIG_HOME"] = str(profile / ".config")
        env["XDG_DATA_HOME"] = str(profile / ".local" / "share")

    log_path = scratch / "client.log"
    with log_path.open("wb") as log:
        process = subprocess.Popen(
            command, cwd=cwd, env=env, stdin=subprocess.DEVNULL,
            stdout=log, stderr=subprocess.STDOUT, start_new_session=platform != "windows",
        )
        try:
            wait_for_start(process, log_path, require_runtime_init=env.get("RELEASE_TAG") != "v0.4.0")
            if windows_long_profile:
                loaded = [line.replace("\\", "/").casefold()
                          for line in log_path.read_text(encoding="utf-8", errors="replace").splitlines()
                          if line.startswith("Loaded modern appearances from ")]
                expected = profile.as_posix().casefold() + "/"
                if not any(expected in line for line in loaded):
                    raise RuntimeError("The client did not report loading appearances from the long profile")
                print("Verified appearance loading from the long profile")
        except RuntimeError:
            print(log_path.read_text(encoding="utf-8", errors="replace")[-12000:], file=sys.stderr)
            raise
        finally:
            if process.poll() is None:
                if platform == "linux":
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(process.pid, signal.SIGKILL)
                else:
                    process.kill()
            process.wait()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform", choices=("windows", "macos", "linux"))
    parser.add_argument("target", type=Path)
    parser.add_argument("scratch", type=Path)
    parser.add_argument("--windows-long-profile", action="store_true")
    args = parser.parse_args()
    if args.windows_long_profile and args.platform != "windows":
        parser.error("--windows-long-profile requires the Windows check")
    smoke(args.platform, args.target.resolve(strict=True), args.scratch.resolve(),
          args.windows_long_profile)


if __name__ == "__main__":
    main()
