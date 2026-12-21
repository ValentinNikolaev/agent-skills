# Zod request test project

The starter for the `zod-direct` prompt is in `tests/fixtures/zod_request_project`. It is a small JavaScript ESM API with one existing handler, public tests, and an exact Zod 4.4.3 lockfile. The handler intentionally accepts invalid values. Keep `tests/zod_request_grader.mjs` outside each trial copy. It checks behavior after implementation.

From the repository root, make two independent copies in absent directories:

```powershell
python tests/materialize_zod_request_project.py I:/scratch/zod-trial-a I:/scratch/zod-trial-b
```

The command reserves two fresh directories before copying, refuses aliases and existing paths, copies only the five starter files, and prints their SHA-256 manifest. The two trials have identical starting bytes. Choose paths outside the repository and save the manifest with trial results. If reservation of the second directory fails, remove the first empty directory yourself after checking its contents.

Bootstrap the npm cache once in a trusted, disposable copy of the starter while network access is available. Run this command from that copy:

```powershell
npm ci --ignore-scripts --no-audit --no-fund
```

Once the tarball is cached, each trial can install and run offline:

```powershell
Set-Location I:/scratch/zod-trial-a
npm ci --offline --ignore-scripts --no-audit --no-fund
npm test
$repo = 'I:/absolute/path/to/llm-skills'
$env:ZOD_TRIAL_DIR = (Get-Location).Path
node (Join-Path $repo 'tests/zod_request_grader.mjs')
```

Replace the `$repo` example with the repository's absolute path. Repeat the commands for the other trial. `npm ci` must succeed offline before treating a trial as reproducible. The grader compares the trial's package and lockfile bytes with the trusted starter, then executes its code. Use it only in a local trusted environment. Do not run submitted code in repository CI. Do not copy `node_modules` or npm cache contents into the starter or commit them. These trials provide offline behavior evidence. They do not replace the repository's release evidence or gates.
