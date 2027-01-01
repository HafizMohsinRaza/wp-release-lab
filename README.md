# WP Release Lab

[![Compare WordPress releases](https://github.com/HafizMohsinRaza/wp-release-lab/actions/workflows/compare.yml/badge.svg)](https://github.com/HafizMohsinRaza/wp-release-lab/actions/workflows/compare.yml)

**Would your release pipeline ship version 2.9.0 over 2.10.0?** Test it with two small ZIPs. Each archive contains a fictional WordPress plugin called Field Notes. You can reproduce a packaging mistake without sharing a client's code or setting up a WordPress site.

WP Release Lab generates 25 named cases, including seven clean controls. Use the ZIPs with any packaging tool, or run the included comparison against [WP Release Check](https://github.com/HafizMohsinRaza/wp-release-check). Everything runs locally with Python 3.10 or newer and the standard library.

[Read the results without installing anything](https://github.com/HafizMohsinRaza/wp-release-lab/actions/workflows/compare.yml) · [Contribute a case](#contribute-a-case) · [Share a packaging example](https://github.com/HafizMohsinRaza/wp-release-check/issues/1)

## Run the lab against a real checker

From the lab directory, get a pinned release of [WP Release Check](https://github.com/HafizMohsinRaza/wp-release-check) and run the downgrade case. These commands assume a fresh checkout of the lab. On Windows you can use `py` instead of `python`.

```sh
git clone --depth 1 --branch v0.2.0 https://github.com/HafizMohsinRaza/wp-release-check.git checker
python lab.py --checker checker/wp_release_check.py --case downgrade
python lab.py --checker checker/wp_release_check.py
```

Look for `Checker matched 1/1 cases` and then `Checker matched 25/25 cases`. The lab succeeds when the checker blocks the downgrade for the right reason. The commands below show how to inspect the two ZIPs yourself.

## Reproduce the downgrade

From a checkout of this repository, run this command in a terminal. Replace `python` with `py` on Windows if needed.

```sh
python lab.py --case downgrade --export example
```

Give your release tool `example/downgrade/candidate.zip` (2.9.0) as the proposed build and `example/downgrade/previous.zip` (2.10.0) as the installed version. It should block this release. Repeat with `--case upgrade` and a fresh output folder for the opposite direction. That release should pass.

With the checkout from the quick start, inspect the downgrade directly.

```sh
python checker/wp_release_check.py example/downgrade/candidate.zip --previous example/downgrade/previous.zip
```

Version 0.2.0 returns exit code 1 and prints this finding.

```text
ERROR DOWNGRADE Version '2.9.0' is older than previous release '2.10.0'.
```

## What changed between releases?

| Scenario | v0.1.0 | v0.2.0 |
| --- | --- | --- |
| 2.10.0 replaces 2.9.0 | Allowed | Allowed |
| 2.9.0 replaces 2.10.0 | Allowed in error | Blocked with DOWNGRADE |
| CSS changes without a new version | Blocked with BUMP | Blocked with BUMP |
| PHP minimum rises under strict policy | Blocked with MINIMUM | Blocked with MINIMUM |
| Plugin name present but Version header missing | Blocked with VERSION | Blocked with VERSION |
| **Cases matching the expected result** | **24 of 25** | **25 of 25** |

[Open a workflow run](https://github.com/HafizMohsinRaza/wp-release-lab/actions/workflows/compare.yml) for the complete comparison. Each job runs the same fixtures on two fixed checker revisions, [v0.1.0](https://github.com/HafizMohsinRaza/wp-release-check/commit/f2dc962f54bab4beba62ee775d871fddcb7e9b99) and [v0.2.0](https://github.com/HafizMohsinRaza/wp-release-check/commit/944dbc58f55e0d80ed4ae562f671072ac70d71cc).

Both projects share a maintainer. These results measure behavior on a small synthetic test set. They say nothing about adoption, overall accuracy on real plugins or runtime compatibility.

## Run the full comparison

```sh
git clone --depth 1 --branch v0.1.0 https://github.com/HafizMohsinRaza/wp-release-check.git older
git clone --depth 1 --branch v0.2.0 https://github.com/HafizMohsinRaza/wp-release-check.git newer
python lab.py --baseline older/wp_release_check.py --checker newer/wp_release_check.py
```

The runner executes each supplied Python checker in a subprocess. Only give it trusted scripts. Each check gets a 15-second timeout. The lab compares diagnostic codes, severity, JSON success and exit status. A crash or an unrelated error cannot pass a case.

| Command or option | Result |
| --- | --- |
| `python lab.py` | List scenarios and the behavior each one tests |
| `python lab.py --export fixtures` | Write all ZIPs and a JSON manifest to a new directory |
| `python lab.py --checker path/to/checker.py --json` | Emit per-case findings and results for automation |
| `python -m unittest -v test_lab` | Check the lab itself without downloading either checker |

The lab returns **0** for a successful export or a fully matching checker, **1** for a checker mismatch and **2** for usage or execution errors. A baseline mismatch is informational. The expected exit in the manifest belongs to the tool being tested.

## Use another checker

Read `manifest.json` from an export. Each entry gives a case name, purpose, SHA-256 hashes for the ZIPs, optional flags, expected findings and expected process exit. The archives use fixed timestamps, sorted paths and uncompressed entries. The manifest uses WP Release Check's vocabulary. Map these expectations to your tool's equivalent behavior.

Some cases express release policies. For example, a missing readme produces a warning in a private build and an error with `--wordpress-org`. The fixtures are for offline package inspection. Do not install them on a live site.

## Contribute a case

Describe one packaging surprise, the result you expected and the result you saw. A small synthetic example is enough. Keep customer files, credentials and private archives out of issues. To contribute code, add a named case in `cases()`, pair a failure with a clean control, run the tests and explain any changed comparison results.

Maintained by Hafiz Mohsin Raza. Developed with assistance from OpenAI Codex. [MIT license](LICENSE).
