# Owner-only GitHub Actions job runner

This repository hosts a single manual GitHub Actions workflow (`.github/workflows/check.yml`) and runner script (`job.py`) locked exclusively to repository owner `Dwayne1337` (account ID `68485800`).

## Security model

- **Owner-only execution**: the workflow only accepts `workflow_dispatch` runs where:
  - `github.repository_id == '1502914163'`
  - `github.repository_owner_id == '68485800'`
  - `github.actor_id == '68485800'`
  - `github.triggering_actor == 'Dwayne1337'`
  - `github.event.sender.id == 68485800`
  - `github.ref == 'refs/heads/main'`
  - `github.run_attempt == 1`
- **Encrypted payloads and outputs**: jobs are packed, encrypted with `JOB_KEY` (AES-256-CBC + PBKDF2-SHA256 + HMAC-SHA256), and attached to a private draft release. Command stdout/stderr is never written to public Actions logs; it is returned in an encrypted result bundle alongside `$JOB_OUT` artifacts.
- **Isolated runner environment**: `job.py` strips GitHub tokens, `JOB_KEY`, runtime tokens, and Actions step-summary/output variables before invoking the job command, then deletes its temporary working directory.
- **Automatic cleanup**: the client cancels/deletes workflow runs and deletes the draft release as soon as results are collected, and sweeps any stale job artifacts older than six hours.

## Supported platforms

| Platform input | GitHub runner |
| --- | --- |
| `linux` | `ubuntu-latest` |
| `linux-arm` | `ubuntu-24.04-arm` |
| `windows` | `windows-latest` |
| `windows-arm` | `windows-11-arm` |
| `macos` | `macos-latest` |

## Usage

Dispatch from the authenticated Mac via Fleet's `$remote-build` helper (`github_run.py`):

```sh
python3 "$SKILL_DIR/scripts/github_run.py" \
  --platform linux,macos,windows \
  --source . \
  --out ./gh-results \
  -- 'cargo test && cp target/debug/app "$JOB_OUT/"'
```

First-time key setup on the Mac stores a random 256-bit key in the macOS login Keychain and sets the `JOB_KEY` repository secret:

```sh
python3 "$SKILL_DIR/scripts/github_run.py" --setup
```
