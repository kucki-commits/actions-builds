# Owner-dispatched build and visual checks

This public repository contains a small, non-sensitive Go visual-diff fixture and a manual GitHub Actions workflow. Only the repository owner can dispatch it. The workflow rejects every actor except GitHub user `Dwayne1337` with account ID `68485800`, and only accepts runs from this repository's `main` branch.

The workflow is a test harness for this repository. It does not receive Codex credentials, private source, SSH keys or Proxmox access. Artifacts expire after one day and the job removes its outputs and Go caches before exiting.

Run from the Mac, where GitHub authentication remains local.

```sh
gh workflow run check.yml --repo Dwayne1337/actions-builds --ref main --field platform=all
gh run list --repo Dwayne1337/actions-builds --workflow check.yml --limit 1
gh run watch RUN_ID --repo Dwayne1337/actions-builds --exit-status
gh run download RUN_ID --repo Dwayne1337/actions-builds --dir results
```

GitHub-hosted runners are for this repository's own build and visual checks. Private project builds remain on the Fleet builders through `$remote-build`.
