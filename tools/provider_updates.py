#!/usr/bin/python3 -I
"""Checks the providers for new versions and installs them. Runs on the server as root, started by systemd.

install_provider_updates.sh puts it in /opt/freerouter. FreeRouter has no access to Docker: it can only leave a request
in data/updates/, and nothing there is trusted beyond the names of known providers.
Usage: provider_updates.py [--nightly]   handle a request, or install every wanted update
"""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path

ROOT = Path("/DATA/Apps/ModelEngines/FreeRouter")
HEALTHY_WITHIN, HEALTHY_IN_A_ROW = 300, 3
SPARE_ROOM = 6 * 1024**3
MOST_HISTORY = 30


@dataclass(frozen=True)
class Provider:
    id: str
    service: str
    container: str
    proxy: str  # "" when nginx is inside the container
    port: int
    source: str  # address of the newest release
    version: tuple[str, ...]  # command that prints the installed version
    build_arg: str = ""  # set when the image is built here


PROVIDERS = {item.id: item for item in (
    Provider("freellmapi", "freellmapi", "freellmapi", "freellmapi_proxy", 29652,
             "https://api.github.com/repos/tashfeenahmed/freellmapi/releases/latest",
             ("inspect", "-f", '{{index .Config.Labels "org.opencontainers.image.version"}}', "freellmapi")),
    Provider("omniroute", "omniroute", "omniroute", "omniroute_proxy", 29651,
             "https://api.github.com/repos/diegosouzapw/OmniRoute/releases/latest",
             ("exec", "omniroute", "node", "-p", "require('/app/package.json').version")),
    Provider("freeclaudecode", "fcc", "freeclaudecode", "", 29657,
             "https://pypi.org/pypi/free-claude-code/json",
             ("exec", "freeclaudecode", "uv", "tool", "list"), "FCC_VERSION"),
)}


class Failed(Exception):
    """Its text is shown in FreeRouter."""


def folder_size(path: Path) -> int:
    return int(subprocess.run(["du", "-sk", str(path)], capture_output=True, text=True, check=True).stdout.split()[0]) * 1024


def copy_folder(path: Path, to: Path) -> None:
    """With owners and links, which shutil does not keep."""
    subprocess.run(["cp", "-a", "--reflink=auto", str(path), str(to)], check=True, timeout=1800)


def number(text: str) -> str:
    found = re.search(r"\d+(?:\.\d+)+", text)
    return found[0] if found else ""


def newer(latest: str, current: str) -> bool:
    return bool(latest and current) and [int(n) for n in latest.split(".")] > [int(n) for n in current.split(".")]


def newest(provider: Provider) -> str:
    request = urllib.request.Request(provider.source, headers={"User-Agent": "provider-updates"})
    with urllib.request.urlopen(request, timeout=20) as answer:
        found = json.loads(answer.read(20_000_000))
    return number(found["info"]["version"] if "info" in found else found["tag_name"])


class Docker:
    def __init__(self, root: Path, config: str) -> None:
        self._root = root
        self._env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "DOCKER_CONFIG": config, "HOME": config}

    def __call__(self, *words: str, wait: int = 120) -> str:
        done = subprocess.run(["docker", *words], cwd=self._root, env=self._env, timeout=wait, text=True,
                              capture_output=True)
        if done.returncode:
            print((done.stderr or done.stdout)[-2000:], file=sys.stderr)  # the journal; may name server paths
            raise Failed(f"docker {' '.join(words[:2])} failed.")
        return done.stdout.strip()


class Mailbox:
    """data/updates/. FreeRouter's container owns the folder, so links in it are never followed."""

    def __init__(self, root: Path) -> None:
        self._folder = os.open(root / "data" / "updates", os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)

    def _read(self, name: str) -> dict:
        try:
            handle = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=self._folder)
            with open(handle, "rb") as file:
                value = json.loads(file.read(10_000))
        except (OSError, ValueError, RecursionError):
            return {}
        return value if isinstance(value, dict) else {}

    @staticmethod
    def _known(value: object) -> list[str]:
        return [name for name in PROVIDERS if isinstance(value, list) and name in value]

    def take(self) -> list[str]:
        """The providers FreeRouter asks to update. The request is gone afterwards."""
        try:
            os.rename("request.json", "request.taken", src_dir_fd=self._folder, dst_dir_fd=self._folder)
        except FileNotFoundError:
            return []
        asked = self._known(self._read("request.taken").get("install"))
        os.unlink("request.taken", dir_fd=self._folder)
        return asked

    def automatic(self) -> list[str]:
        off = self._known(self._read("auto.json").get("off"))
        return [name for name in PROVIDERS if name not in off]

    def publish(self, status: dict) -> None:
        name = f".status-{os.getpid()}-{time.time_ns()}"
        handle = os.open(name, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o644, dir_fd=self._folder)
        with open(handle, "w") as file:
            json.dump(status, file)
        os.replace(name, "status.json", src_dir_fd=self._folder, dst_dir_fd=self._folder)


class Status:
    """What the updater knows. The root-only file is the real one; FreeRouter gets a copy."""

    def __init__(self, root: Path, mailbox) -> None:
        self._file = root / ".provider-updates.json"
        self._mailbox = mailbox
        try:
            self._data = json.loads(self._file.read_text())
        except (OSError, ValueError):
            self._data = {"checked": None, "providers": {}, "history": []}

    def of(self, name: str) -> dict:
        return self._data["providers"].setdefault(
            name, {"current": "", "latest": "", "state": "idle", "refused": "", "note": ""})

    def set(self, name: str, **facts: str) -> None:
        self.of(name).update(facts)
        self.save()

    def checked(self) -> None:
        self._data["checked"] = time.time()
        self.save()

    def add(self, name: str, ok: bool, before: str, after: str) -> None:
        row = {"at": time.time(), "provider": name, "ok": ok, "from": before, "to": after}
        self._data["history"] = [row, *self._data["history"]][:MOST_HISTORY]
        self.save()

    def save(self) -> None:
        draft = self._file.with_suffix(".new")
        draft.write_text(json.dumps(self._data))
        os.replace(draft, self._file)
        self._mailbox.publish(self._data)


class Updater:
    def __init__(self, root: Path, docker, status: Status, latest=newest, answers=None, sleep=time.sleep) -> None:
        self._root = root
        self._docker = docker
        self._status = status
        self._latest = latest
        self._answers = answers or self._health
        self._sleep = sleep

    @staticmethod
    def _health(provider: Provider) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{provider.port}/health", timeout=6) as answer:
                return answer.status == 200
        except OSError:
            return False

    def _folder(self, provider: Provider) -> Path:
        return self._root / "providers" / provider.id

    def _saved(self, provider: Provider) -> Path:
        return self._folder(provider) / "data.before-update"

    def _version(self, provider: Provider) -> str:
        try:
            return number(self._docker(*provider.version))
        except (Failed, subprocess.TimeoutExpired):
            return ""

    def check(self) -> None:
        for provider in PROVIDERS.values():
            facts = {"current": self._version(provider) or self._status.of(provider.id)["current"]}
            try:
                facts["latest"] = self._latest(provider)
            except (OSError, ValueError, KeyError, TypeError) as error:
                print(f"{provider.id}: no release list ({type(error).__name__})", file=sys.stderr)
            self._status.set(provider.id, **facts)
        self._status.checked()

    def wanted(self, automatic: list[str]) -> list[str]:
        """A version that failed once is installed again only by hand."""
        rows = {name: self._status.of(name) for name in automatic}
        return [name for name, row in rows.items()
                if newer(row["latest"], row["current"]) and row["latest"] != row["refused"]]

    def recover(self) -> None:
        """Ends an update that a restart of the server cut off."""
        for provider in PROVIDERS.values():
            marker = self._saved(provider) / "unfinished"
            if marker.exists():
                image, name, current, latest = json.loads(marker.read_text())
                try:
                    self._undo(provider, image, name)
                except (Failed, OSError, subprocess.SubprocessError) as error:
                    print(f"{provider.id}: the undo failed, the next run tries again: {error}", file=sys.stderr)
                    continue
                self._status.set(provider.id, refused=latest, note="The server restarted during the update.")
                self._status.add(provider.id, False, current, latest)

    def line_up(self, names: list[str]) -> None:
        for name in PROVIDERS:
            self._status.set(name, state="waiting" if name in names else "idle")

    def install(self, name: str) -> None:
        provider, row = PROVIDERS[name], self._status.of(name)
        current, latest = row["current"], row["latest"]
        if not newer(latest, current):
            self._status.set(name, state="idle")
            return
        self._status.set(name, state="updating", note="")
        try:
            done = self._replace(provider, current, latest)
        except (Failed, OSError, subprocess.SubprocessError) as error:
            text = str(error) if isinstance(error, Failed) else f"The update stopped ({type(error).__name__})."
            print(f"{name}: {text}", file=sys.stderr)
            self._status.set(name, state="idle", refused=latest, note=text)
            self._status.add(name, False, current, latest)
            return
        if not done:
            self._status.set(name, state="idle", note=f"Version {latest} has no image to download yet.")
            return
        installed = self._version(provider) or latest
        self._status.set(name, state="idle", current=installed, refused="", note="")
        self._status.add(name, True, current, installed)

    def _replace(self, provider: Provider, current: str, latest: str) -> bool:
        data, saved = self._folder(provider) / "data", self._saved(provider)
        marker = saved / "unfinished"
        if marker.exists():
            raise Failed("An earlier update could not be undone yet.")
        if shutil.disk_usage(self._root).free < SPARE_ROOM + folder_size(data):
            raise Failed("Not enough free disk space.")
        old, name = self._docker("inspect", "-f", "{{.Image}} {{.Config.Image}}", provider.container).split()
        if provider.build_arg:
            self._docker("compose", "build", "--build-arg", f"{provider.build_arg}={latest}", provider.service, wait=1800)
        else:
            self._docker("pull", "-q", name, wait=1800)
        if self._docker("image", "inspect", "-f", "{{.Id}}", name) == old:
            return False
        if saved.exists():
            shutil.rmtree(saved)
        saved.mkdir(mode=0o700)
        marker.write_text(json.dumps([old, name, current, latest]))
        try:
            self._docker("compose", "stop", provider.service)
            copy_folder(data, saved / "part")
            os.rename(saved / "part", saved / "data")  # an undo brings back only a whole copy
            self._start(provider)
            if not self._healthy(provider):
                raise Failed("Did not start, so it was undone.")
        except BaseException:
            self._undo(provider, old, name)
            raise
        marker.unlink()
        self._keep(provider, old)
        return True

    def _start(self, provider: Provider) -> None:
        self._docker("compose", "up", "-d", "--no-build", "--no-deps", provider.service, wait=300)
        if provider.proxy:  # nginx keeps the old address of a new container
            self._docker("compose", "restart", provider.proxy)

    def _healthy(self, provider: Provider) -> bool:
        row = 0
        for _ in range(HEALTHY_WITHIN // 5):
            self._sleep(5)
            row = row + 1 if self._answers(provider) else 0
            if row == HEALTHY_IN_A_ROW:
                return True
        return False

    def _undo(self, provider: Provider, image: str, name: str) -> None:
        data, saved = self._folder(provider) / "data", self._saved(provider)
        self._docker("compose", "stop", provider.service)
        if (saved / "data").exists():
            if data.exists():
                os.rename(data, saved / "changed")
            os.rename(saved / "data", data)
        refused = self._docker("image", "inspect", "-f", "{{.Id}}", name)
        self._docker("tag", image, name)
        self._start(provider)
        shutil.rmtree(saved)
        if refused != image:
            self._drop(refused)

    def _keep(self, provider: Provider, image: str) -> None:
        """One earlier image stays for an undo by hand; the one before it goes, because each takes up to 2 GB."""
        name = f"freerouter-before/{provider.id}:latest"
        older = self._docker("image", "ls", "-q", "--no-trunc", name)
        self._docker("tag", image, name)
        if older and older != image:
            self._drop(older)

    def _drop(self, image: str) -> None:
        try:
            self._docker("image", "rm", image)
        except (Failed, subprocess.TimeoutExpired):
            print("An old image was not removed.", file=sys.stderr)


def main() -> None:
    import fcntl  # not on Windows, where the tests run
    os.umask(0o022)
    try:
        mailbox = Mailbox(ROOT)
    except FileNotFoundError:
        sys.exit("FreeRouter has no data/updates folder yet. Update FreeRouter first.")
    with tempfile.TemporaryDirectory() as config:  # /root is read-only on ZimaOS
        lock = os.open(ROOT, os.O_RDONLY)
        fcntl.flock(lock, fcntl.LOCK_EX)  # shared with /opt/freerouter/update
        updater = Updater(ROOT, Docker(ROOT, config), Status(ROOT, mailbox))
        updater.recover()
        asked = mailbox.take()
        updater.line_up(asked)
        updater.check()
        if "--nightly" in sys.argv:
            asked += [name for name in updater.wanted(mailbox.automatic()) if name not in asked]
        for name in asked:
            updater.install(name)


if __name__ == "__main__":
    main()
