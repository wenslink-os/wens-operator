# WENS Operator v0.1.0

An independent, MIT-licensed, evidence-first local automation prototype by WENSLink Private Limited. The initial release is a safety and verification core, not yet a universal desktop agent or a Jiwa replacement.

## Quick start

Python 3.11+; the core uses only the standard library. No GPU, AI account, or paid API required for supported commands. From the repository root:

```sh
python -m operator_core run "note demo.txt: Hello"
python -m operator_core run "note demo.txt: Hello" --apply
python -m operator_core run "check demo.txt" --apply
python -m operator_core history
python -m operator_core gui
```

Tkinter must be available to launch the optional desktop UI. Windows Python commonly includes it; on Linux the OS may package it separately. Run commands without `--apply` to preview. The default storage directory is `~/.wens-operator`, with note files under `files/`. Choose a separate root via `--root PATH` before the subcommand. Use only one Operator process per root at a time.

## Supported commands

- `note name.txt: text`, `check name.txt`, `list files`
- `টোকা name.txt: লিখনী`, `পৰীক্ষা name.txt`, `ফাইল দেখুৱাওক`
- `open https://example.com`, `open editor`, `open calculator` (native dispatch, not proof of completion)
- A strict JSON array with up to 20 allowlisted actions. Example: `[{"action":"write_note","name":"hello.txt","text":"Hello"},{"action":"check_file","name":"hello.txt"}]`.
- `rollback RUN_ID --apply`: remove files created in that run only when all still match the verified digests; refuses modified files. Not a general undo system.

## Optional local model

An existing local OpenAI-compatible inference server (for example llama.cpp) can turn natural language into proposals: `python -m operator_core run "show my workspace" --local-port 8080 --model local`. It is never contacted for recognized deterministic commands. The endpoint is fixed to loopback, proxies and redirects are disabled, model responses are validated against the action allowlist, and model-generated plans cannot execute directly. Review the returned JSON and submit it separately with `--apply`. No model is bundled, no cloud API is configured. Model integration is mock-tested only; live server testing is outstanding.

## Evidence and behavior

Each applied action records a SHA-256 chained receipt. File creation is exclusive (no overwrite); verified file actions read back the content or compute its digest. Browser/application actions report `dispatched`, not `verified`. Failed steps stop a workflow; earlier steps may already have succeeded. Receipt hashes detect casual changes but are not signed or externally anchored, so an attacker with write access can rewrite the chain. Receipts omit note text but can contain filenames.

See [security](SECURITY.md) and [research and roadmap](docs/RESEARCH.md). No upstream Jiwa code or assets are included; inspiration is acknowledged.

## Test

```sh
python -m unittest discover -s tests -v
```

CI defines Windows, macOS and Linux test matrices. CI has not run on GitHub yet. The initial local tests run on Linux only; real desktop interaction and Tk UI have not been validated on physical machines.
