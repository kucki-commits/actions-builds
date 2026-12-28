# Owner-only GitHub Actions job runner

This repository hosts a manual GitHub Actions workflow (`.github/workflows/check.yml`) and runner script (`job.py`) locked exclusively to repository owner `kucki-commits` (account ID `371821928`).

## Security model

- **Owner-only execution**: the workflow only accepts `workflow_dispatch` runs where:
  - `github.repository_id == '1505542754'`
  - `github.repository_owner_id == '371821928'`
  - `github.actor_id == '371821928'`
  - `github.triggering_actor == 'kucki-commits'`
  - `github.ref == 'refs/heads/main'`
  - `github.run_attempt == 1`
- **Encrypted payloads and outputs**: jobs are packed, encrypted with `JOB_KEY` (AES-256-CBC + PBKDF2-SHA256 + HMAC-SHA256), and attached to a private draft release. Command stdout/stderr is never written to public Actions logs; it is returned in an encrypted result bundle alongside `$JOB_OUT` artifacts.
- **Isolated runner environment**: `job.py` strips GitHub tokens, `JOB_KEY`, runtime tokens, and Actions step-summary/output variables before invoking the job command, then deletes its temporary working directory.
- **Automatic cleanup**: the client attempts to remove its workflow runs and draft release after collection. Before dispatch it also checks the first 100 releases and first 100 completed runner workflow runs for leftover job drafts and runs older than six hours. This sweep is best effort.

## Supported platforms

| Platform input | GitHub runner |
| --- | --- |
| `linux` | `ubuntu-latest` |
| `linux-arm` | `ubuntu-24.04-arm` |
| `windows` | `windows-latest` |
| `windows-arm` | `windows-11-arm` |
| `macos` | `macos-26` |

## Usage

Dispatch from the authenticated Mac via Fleet's `$remote-build` helper (`github_run.py`):

```sh
python3 "$SKILL_DIR/scripts/github_run.py" \
  --platform linux,macos,windows \
  --source . \
  --out ../gh-results \
  -- 'cargo test && cp target/debug/app "$JOB_OUT/"'
```

Keep decrypted results outside the source directory. The client includes untracked, nonignored files in Git source uploads. This repository ignores the client's default `/gh-results/` directory.

First-time key setup on the Mac stores a random 256-bit key in the macOS login Keychain and sets the `JOB_KEY` repository secret:

```sh
python3 "$SKILL_DIR/scripts/github_run.py" --setup
```

## Developer ID signing

The separate `sign-macos.yml` workflow runs on `macos-latest` and additionally requires `github.event.sender.id == 371821928`. It runs only on the first attempt of an owner dispatch from main. It never runs the app or any build command. The general job runner has no access to the signing environment.

Before upload, confirm the app is self-contained, ad hoc signed and contains no nested code. The workflow rejects symlinks and verifies signatures recursively. Recursive verification alone allows valid nested code and does not establish that the input signature is ad hoc.

1. Restrict the `macos-signing` environment to the main branch before adding credentials. Use only environment secrets `MACOS_DEVELOPER_ID_P12` (base64 of a password-protected PKCS#12 containing one Developer ID Application identity) and `MACOS_DEVELOPER_ID_PASSWORD`. Never use repository secrets or job payloads for these values.
2. Upload the reviewed ZIP containing one ad-hoc signed app as `unsigned.zip` to a new draft release. Keep it private. Dispatch the signing workflow with the numeric draft ID and the original ZIP's SHA-256 from the trusted build.
3. Download `signed.zip` from that draft, compare its SHA-256 with the workflow output, and verify the extracted app with `codesign --verify --deep --strict --verbose=2` and `codesign -dv --verbose=4`. Confirm the expected Developer ID and team.
4. Delete the draft and remove both one-time environment secrets after the run, including on failure. Never publish the draft.

This workflow uses a temporary keychain and a secure timestamp. Notarization is a separate step. Draft attachments are accessible to repository writers. The general runner's automatic encrypted transfer and cleanup apply only to its own jobs.
