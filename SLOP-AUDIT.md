# Owner job runner audit

**Eight lines of runner code can go under the hosted workflow contract.** Five implement unused HTTP options and three translate an error for older Python versions. The higher priority is to keep prior results out of new jobs and make signing preparation stop on a failed file scan.

Reviewed [b3ca549](https://github.com/kucki-commits/actions-builds/tree/b3ca54987a69b8cde90693590ec1a3daba5f1078). All locations below refer to that revision. This report proposes changes only.

## Deletion ledger

| Location | Net lines | Risk | Evidence and strongest objection |
| --- | ---: | --- | --- |
| [job.py](job.py#L44-L56) 49–53 | 5 | Low | The sole call at 218 lists releases with GET, no custom headers or body. Narrow the signature and request construction at 44–47 and 54 and adjust 218 in place. Keep authorization, API version, timeout and JSON response handling. A separate client really does need general request options, but it implements its own helper. |
| [job.py](job.py#L148-L153) 150, 152–153 | 3 | Low on hosted runners | Keep line 151 with its data filter and remove only the try/except and diagnostic. [check.yml](.github/workflows/check.yml#L51-L57) requires Python 3.12+, which [supports the filter](https://docs.python.org/3.12/library/tarfile.html#tarfile.TarFile.extractall). Older standalone interpreters would lose a friendly message. Today an unrelated TypeError gets mislabeled as missing filter support. |

The two sets of physical lines are disjoint. Signature edits, indentation, blank lines, documentation fixes and speculative refactors earn no additional credit. If older standalone Python needs the diagnostic, the total drops to **five**. No line in the workflows or signing script qualified.

## Correctness findings

These are static failure paths. No live job failure, disclosure or signing bypass was observed.

| Priority | Where | Impact and suggested correction |
| --- | --- | --- |
| High | [.gitignore](.gitignore#L1), [README](README.md#L34-L38), Fleet client 234–268, 535–540 | The example writes decrypted output under the source root in `gh-results/`. Only `/results/` is ignored. The client includes untracked, nonignored files, so the next upload can contain earlier logs, metadata and artifacts. They are also eligible for accidental staging. Ignore the documented directory and keep outputs outside the source tree when possible. Encryption in transit still applies. |
| High | [sign-macos.sh](sign-macos.sh#L9-L14) 11 | The empty-string test checks only the output of `find`. A traversal error with empty stdout satisfies the test even with `set -e`. Check command success separately, then reject any match. Later signature checks may still fail independently. |
| Medium | [job.py](job.py#L179-L200) 185, 204, 212–214 and [check.yml](.github/workflows/check.yml#L33) | The minimum 30-second wait can consume the upload reserve. A five-minute job reserves 90 seconds. After 200 seconds of setup only 10 command seconds remain, yet the runner grants 30. After 280 seconds the same grant exceeds the entire job limit. Checkout also precedes the script clock. Respect remaining time and return a timeout result when the command budget is gone. |
| Medium | [job.py](job.py#L169-L176) 171 and [197](job.py#L197) | Windows ignores the result of `taskkill`. If termination fails and the child stays alive, the following wait has no timeout. The outer job can end before results upload. Check termination and bound the final wait. |

### Documentation and contract gaps

- [README line 12](README.md#L12) lists a sender check removed from the general workflow in `b8b5118`. [Signing](.github/workflows/sign-macos.yml#L18-L26) still checks it. The general job retains repository, owner, actor, triggering actor, ref and attempt checks. Clarify the scope of the claim.
- [README line 27](README.md#L27) says `macos-latest`. The [general workflow](.github/workflows/check.yml#L32) pins `macos-26` since `6dd2cb5`. Signing still uses `macos-latest`.
- [README line 17](README.md#L17) overstates cleanup. The installed Fleet client at lines 322–334 and 533 makes a best-effort sweep on invocation, checking only the first 100 releases and first 100 completed runs. Older entries can survive.
- [README lines 49–52](README.md#L49-L52) rely on operator review for an ad hoc input signature and absence of nested code. [Line 14](sign-macos.sh#L14) verifies signatures recursively. Valid nested signatures can pass. State explicitly which conditions the operator must check.

## Catalog and rejected candidates

Public cleanup patches supplied examples to look for. Similarity alone cannot establish authorship or justify deletion.

| Pattern | Example from the web | Local verdict |
| --- | --- | --- |
| Assertions that cannot fail | [Mission Control #1709](https://github.com/teamupstart/mission-control/pull/1709) replaced constant true assertions and dropped a source-regex test. | No tracked tests. The manifest's Python and Bash syntax checks can fail, but provide no behavioral coverage. |
| Pass-through layers and unused options | [Trestle #248](https://github.com/open-lakehouse/trestle/pull/248) removed a redundant topology re-export. | Five unused HTTP lines above. Keep the logger for its prefix and flush, and the redirect handler for token isolation. |
| Narration and stale comments | [OpenWrangler #1869](https://github.com/Matt17BR/openwrangler/pull/1869) removed exploratory narration from R tests. | The comments at job.py 69, 199 and 244 explain credential handling, process cleanup and privacy. Keep all three. |
| Obsolete compatibility | [OpenGame #984](https://github.com/nexu-io/opengame/pull/984) removed desktop assumptions from cloud-only instructions. | Three diagnostic lines above. Keep Windows shell and OpenSSL discovery because both Windows platforms remain supported. |
| Impossible cases and ineffective checks | [Trestle #248](https://github.com/open-lakehouse/trestle/pull/248) fixed an advertised flag that had no effect. | The unsupported-filter explanation is already counted. A missing source directory is valid for standalone commands. The upload return at job.py 98 is ignored, but decoding rejects malformed nonempty responses. Removing it changes failure behavior. |
| Repeated logic | [Trestle #248](https://github.com/open-lakehouse/trestle/pull/248) consolidated repeated output builders. | Signing lines 12–13 and 41–42 run in separate processes. The draft can change before upload. Both workflows need their own owner checks. Platform choices, validation and runner mapping have distinct roles. Keep all of them. |

Other objections checked during review included the different read/write order of the two streaming transfer paths and the user environment overlay at job.py 182–184. Supplying a reserved variable name supplies the caller's own value. It does not retrieve the stripped credential.

## Coverage and validation

The lead and three independent reviewers read all seven tracked files in full. A second reviewer challenged each candidate against callers, configuration, history and failure behavior. The final ledger counts only findings that survived that review.

| Files | Lines read |
| --- | ---: |
| [job.py](job.py), [sign-macos.sh](sign-macos.sh) | 269 + 47 |
| [check.yml](.github/workflows/check.yml), [sign-macos.yml](.github/workflows/sign-macos.yml) | 57 + 64 |
| [build-manifest.json](build-manifest.json), [.gitignore](.gitignore), [README.md](README.md) | 21 + 3 + 56 |
| **Total before this report** | **517** |

The workflows check out individual scripts and invoke them directly. No package exports, plugin loading, build-time imports or separate test files were present. The installed Fleet `remote-build/scripts/github_run.py` was also inspected. It creates the job specification, dispatches by workflow name, tracks the run title and retrieves a platform-named asset. It never imports the runner. GitHub reported zero forks at review time. Private copies and undocumented standalone callers cannot be ruled out.

Git history confirmed the two workflow changes. Git's ignore lookup matched `results/job.log` and left `gh-results/job.log` unmatched. This was a static audit. No build, syntax job, signing operation or runtime test was run.
