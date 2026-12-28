#!/usr/bin/env python3
"""Run one encrypted owner job on a GitHub-hosted runner.

The job payload is attached to a draft release, which only accounts with push
access can see. It is encrypted with the JOB_KEY secret and authenticated with
HMAC-SHA256. The command's output never reaches the public workflow log: it is
captured in an encrypted result bundle uploaded to the same draft release.
"""
import hashlib
import hmac
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import time
import urllib.error
import urllib.parse
import urllib.request

API = "https://api.github.com"
UPLOADS = "https://uploads.github.com"
MAC_SIZE = 32
SECRET_ENV = ("GH_TOKEN", "GITHUB_TOKEN", "JOB_KEY", "JOB_ENC", "ACTIONS_RUNTIME_TOKEN",
              "ACTIONS_ID_TOKEN_REQUEST_TOKEN", "ACTIONS_ID_TOKEN_REQUEST_URL",
              "ACTIONS_RESULTS_URL", "ACTIONS_RUNTIME_URL", "ACTIONS_CACHE_URL",
              "GITHUB_ENV", "GITHUB_OUTPUT", "GITHUB_PATH", "GITHUB_STATE", "GITHUB_STEP_SUMMARY")


def log(message):
    print(f"[job] {message}", flush=True)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def api(path, token):
    request = urllib.request.Request(API + path)
    request.add_header("Authorization", f"Bearer {token}")
    request.add_header("Accept", "application/vnd.github+json")
    request.add_header("X-GitHub-Api-Version", "2022-11-28")
    with urllib.request.urlopen(request, timeout=300) as response:
        payload = response.read()
    return json.loads(payload) if payload else None


def download_asset(repo, asset_id, token, destination):
    request = urllib.request.Request(f"{API}/repos/{repo}/releases/assets/{asset_id}")
    request.add_header("Authorization", f"Bearer {token}")
    request.add_header("Accept", "application/octet-stream")
    opener = urllib.request.build_opener(NoRedirect)
    try:
        response = opener.open(request, timeout=300)
    except urllib.error.HTTPError as redirect:
        if redirect.code not in (301, 302, 307, 308):
            raise
        # The storage URL is pre-signed; never forward the GitHub token there.
        response = urllib.request.urlopen(redirect.headers["Location"], timeout=300)
    with response, open(destination, "wb") as handle:
        shutil.copyfileobj(response, handle, 1 << 20)


def upload_asset(repo, release_id, token, name, path):
    size = path.stat().st_size
    query = urllib.parse.urlencode({"name": name})
    target = f"/repos/{repo}/releases/{release_id}/assets?{query}"
    conn = http.client.HTTPSConnection("uploads.github.com", timeout=300)
    try:
        conn.putrequest("POST", target)
        conn.putheader("Authorization", f"Bearer {token}")
        conn.putheader("Accept", "application/vnd.github+json")
        conn.putheader("X-GitHub-Api-Version", "2022-11-28")
        conn.putheader("User-Agent", "actions-builds-runner")
        conn.putheader("Content-Type", "application/octet-stream")
        conn.putheader("Content-Length", str(size))
        conn.endheaders()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1 << 20), b""):
                conn.send(chunk)
        response = conn.getresponse()
        payload = response.read()
        if response.status >= 400:
            raise urllib.error.HTTPError(
                f"{UPLOADS}{target}", response.status, response.reason, response.headers, None
            )
        return json.loads(payload) if payload else None
    finally:
        conn.close()


def mac_key(key):
    return hashlib.sha256(b"actions-builds-mac:" + key.encode()).digest()


def openssl(*args, key):
    exe = shutil.which("openssl")
    if not exe and os.name == "nt":
        candidate = Path(r"C:\Program Files\Git\usr\bin\openssl.exe")
        if candidate.exists():
            exe = str(candidate)
    if not exe:
        raise SystemExit("openssl is not installed on this runner")
    env = dict(os.environ, JOB_ENC=key)
    subprocess.run([exe, "enc", "-aes-256-cbc", "-pbkdf2", "-iter", "200000", "-md", "sha256",
                    "-pass", "env:JOB_ENC", *args], check=True, env=env)


def encrypt(source, destination, key):
    cipher = destination.with_suffix(".tmp")
    openssl("-salt", "-in", str(source), "-out", str(cipher), key=key)
    digest = hmac.new(mac_key(key), digestmod=hashlib.sha256)
    with open(cipher, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    with open(destination, "wb") as out, open(cipher, "rb") as handle:
        out.write(digest.digest())
        shutil.copyfileobj(handle, out, 1 << 20)
    cipher.unlink()


def decrypt(source, destination, key):
    cipher = destination.with_suffix(".tmp")
    digest = hmac.new(mac_key(key), digestmod=hashlib.sha256)
    with open(source, "rb") as handle, open(cipher, "wb") as out:
        tag = handle.read(MAC_SIZE)
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
            out.write(chunk)
    if len(tag) != MAC_SIZE or not hmac.compare_digest(tag, digest.digest()):
        cipher.unlink()
        raise SystemExit("Job payload failed authentication")
    openssl("-d", "-in", str(cipher), "-out", str(destination), key=key)
    cipher.unlink()


def extract(archive, destination):
    with tarfile.open(archive, "r:gz") as bundle:
        bundle.extractall(destination, filter="data")


def shell_command(shell, command):
    if shell == "bash":
        bash = r"C:\Program Files\Git\bin\bash.exe" if os.name == "nt" else None
        bash = bash if bash and Path(bash).exists() else shutil.which("bash")
        return [bash, "-eo", "pipefail", "-c", command]
    if shell == "pwsh":
        return [shutil.which("pwsh") or "pwsh", "-NoLogo", "-NoProfile", "-NonInteractive", "-Command",
                "$ErrorActionPreference='Stop'; " + command]
    if shell == "cmd" and os.name == "nt":
        return ["cmd.exe", "/d", "/s", "/c", command]
    raise SystemExit(f"Unsupported shell {shell!r} on this runner")


def stop_tree(process):
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)],
                           capture_output=True, timeout=10, check=True)
        except (OSError, subprocess.SubprocessError):
            try:
                process.kill()
            except OSError:
                # The bounded wait below determines whether the process exited.
                pass
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def run(spec, source, out, log_path, deadline):
    shell = spec.get("shell", "bash")
    slash = (lambda p: str(p).replace("\\", "/")) if shell == "bash" else str
    env = {k: v for k, v in os.environ.items() if k not in SECRET_ENV}
    env.update({str(k): str(v) for k, v in spec.get("env", {}).items()})
    env.update({"JOB_SRC": slash(source), "JOB_OUT": slash(out), "CI": "true"})
    started = time.monotonic()
    timed_out = False
    with open(log_path, "wb") as handle:
        if started >= deadline:
            handle.write(b"[runner] Command budget exhausted before launch.\n")
            return -1, True, 0.0
        kwargs = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
        process = subprocess.Popen(shell_command(shell, spec["command"]), cwd=source, env=env,
                                   stdin=subprocess.DEVNULL, stdout=handle, stderr=subprocess.STDOUT, **kwargs)
        try:
            code = process.wait(timeout=max(0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            timed_out = True
            stop_tree(process)
            try:
                code = process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                handle.write(b"[runner] Process still running after termination request.\n")
                code = -1
        if not timed_out and os.name != "nt":
            stop_tree(process)  # Reap background processes left by the command.
    return code, timed_out, time.monotonic() - started


def main():
    started = time.monotonic()
    job_id = os.environ["JOB_ID"]
    platform = os.environ["JOB_PLATFORM"]
    if not re.fullmatch(r"[0-9a-f]{32}", job_id) or not re.fullmatch(r"[a-z-]{3,16}", platform):
        raise SystemExit("Invalid job request")
    repo, token, key = os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"], os.environ["JOB_KEY"]
    if not re.fullmatch(r"[0-9a-f]{64}", key):
        raise SystemExit("JOB_KEY secret is missing or malformed")
    minutes = int(os.environ["JOB_TIMEOUT"])
    reserve = min(300, max(90, minutes * 60 // 4))
    deadline = started + minutes * 60 - reserve

    name = f"job-{job_id}"
    release = next((r for page in range(1, 6)
                    for r in api(f"/repos/{repo}/releases?per_page=100&page={page}", token)
                    if r.get("draft") and r.get("name") == name), None)
    if not release:
        raise SystemExit("Job release not found")
    asset = next((a for a in release["assets"] if a["name"] == "job.bin"), None)
    if not asset:
        raise SystemExit("Job payload not found")

    root = Path(os.environ.get("RUNNER_TEMP", "/tmp")) / f"job-{job_id[:8]}"
    shutil.rmtree(root, ignore_errors=True)
    source, out = root / "src", root / "out"
    source.mkdir(parents=True)
    out.mkdir()
    try:
        download_asset(repo, asset["id"], token, root / "job.bin")
        decrypt(root / "job.bin", root / "job.tar.gz", key)
        extract(root / "job.tar.gz", root / "payload")
        spec = json.loads((root / "payload" / "job.json").read_text(encoding="utf-8"))
        if (root / "payload" / "src").is_dir():
            source.rmdir()
            (root / "payload" / "src").rename(source)
        log(f"payload {asset['size']} bytes ready")

        error = None
        try:
            code, timed_out, elapsed = run(spec, source, out, root / "job.log", deadline)
        except Exception as failure:  # Report runner-side failures privately.
            code, timed_out, elapsed, error = -1, False, 0.0, f"{type(failure).__name__}: {failure}"
            with open(root / "job.log", "a", encoding="utf-8") as handle:
                handle.write(f"\n[runner] {error}\n")
        log(f"command finished in {elapsed:.0f}s")
        result = {"exit_code": code, "timed_out": timed_out, "seconds": round(elapsed, 1), "error": error,
                  "platform": platform, "runner_os": os.environ.get("RUNNER_OS"),
                  "runner_arch": os.environ.get("RUNNER_ARCH"), "image": os.environ.get("ImageOS"),
                  "image_version": os.environ.get("ImageVersion")}
        (root / "result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
        with tarfile.open(root / "result.tar.gz", "w:gz") as bundle:
            bundle.add(root / "result.json", "result.json")
            bundle.add(root / "job.log", "job.log")
            bundle.add(out, "out")
        encrypt(root / "result.tar.gz", root / "result.bin", key)
        upload_asset(repo, release["id"], token, f"result-{platform}.bin", root / "result.bin")
        log(f"encrypted result uploaded ({(root / 'result.bin').stat().st_size} bytes)")
    finally:
        shutil.rmtree(root, ignore_errors=True)


if __name__ == "__main__":
    try:
        main()
    except urllib.error.HTTPError as error:
        sys.exit(f"GitHub API error {error.code}")
