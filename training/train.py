"""One command: train -> export -> measure baseline vs new model -> switch the app to it.

    uv run python train.py            # full run
    uv run python train.py --help     # all options

Baseline and model are measured in one pass on purpose: every new recording changes
the train/test split, so measurements from separate runs are not comparable.

Stdlib only. Each step is a child process of the interpreter running this script
(the training venv). The config is switched only after every step succeeded.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import time
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
CONFIG_PATH = SCRIPT_DIR.parent / "src" / "config.yaml"
ADAPTER_DIR = Path("out") / "best"
DUMP_BASE = "dump_base.json"
DUMP_FT = "dump_ft.json"
# Only horizontal whitespace and no CR/LF in the value: keeps CRLF line endings intact.
MODEL_PATH_RE = re.compile(r"^([ \t]*model_path:)[^\r\n]*", re.MULTILINE)


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        description=(
            "Train a LoRA adapter, export it to CTranslate2, measure baseline vs new model "
            "on the same test split, and point src/config.yaml at the new model."
        ),
        epilog="Do not dictate while it runs: new recordings change the train/test split.",
    )
    ap.add_argument(
        "--epochs", type=float, default=3.0,
        help="training epochs passed to train_lora.py (default: 3)",
    )
    ap.add_argument(
        "--lr", type=float, default=2e-4,
        help="learning rate passed to train_lora.py (default: 2e-4; see README Lessons learned before raising it)",
    )
    ap.add_argument(
        "--base-model-dir", default="../models/turbo",
        help="base CTranslate2 model used as the baseline (default: ../models/turbo, relative to training/)",
    )
    ap.add_argument(
        "--output-dir", default=None,
        help="export destination (default: ../models/turbo-ft-YYYYMMDD-HHMM). An existing dir is "
             "replaced only if it contains model.bin",
    )
    ap.add_argument(
        "--skip-train", action="store_true",
        help="reuse the existing out/best adapter and skip the TRAIN step",
    )
    ap.add_argument(
        "--quick", action="store_true",
        help="skip BASELINE, FINE-TUNED, BOOTSTRAP and TERM HITS (no measurement)",
    )
    ap.add_argument(
        "--no-switch", action="store_true",
        help="do not point src/config.yaml model_path at the new model",
    )
    args = ap.parse_args(argv)
    if args.output_dir is None:
        args.output_dir = f"../models/turbo-ft-{datetime.now():%Y%m%d-%H%M}"
    return args


def fmt(seconds: float) -> str:
    h, rem = divmod(int(seconds), 3600)
    m, s = divmod(rem, 60)
    return f"{h:02d}:{m:02d}:{s:02d}"


def run_cmd(cmd: list[str]) -> int:
    env = {**os.environ, "PYTHONUNBUFFERED": "1"}
    return subprocess.run(cmd, cwd=SCRIPT_DIR, env=env).returncode


def switch_config(model_dir: Path) -> str:
    model = model_dir.resolve().as_posix()
    with open(CONFIG_PATH, encoding="utf-8", newline="") as f:
        text = f.read()
    new, count = MODEL_PATH_RE.subn(lambda m: f"{m.group(1)} {model}", text)
    if count == 0:
        raise RuntimeError(f"model_path not found in {CONFIG_PATH}")
    with open(CONFIG_PATH, "w", encoding="utf-8", newline="") as f:
        f.write(new)
    return model


def preflight(args: argparse.Namespace) -> str | None:
    out = Path(args.output_dir)
    if out.exists() and not (out / "model.bin").is_file():
        return f"Refusing to delete '{out}': not a CTranslate2 export (no model.bin)"
    if args.skip_train and not ADAPTER_DIR.is_dir():
        return f"--skip-train given but adapter dir '{ADAPTER_DIR}' does not exist"
    if not args.quick and not Path(args.base_model_dir).is_dir():
        return f"base model dir '{args.base_model_dir}' does not exist"
    if not args.no_switch:
        if not CONFIG_PATH.is_file():
            return f"config not found: {CONFIG_PATH}"
        if not MODEL_PATH_RE.search(CONFIG_PATH.read_text(encoding="utf-8")):
            return f"model_path not found in {CONFIG_PATH}"
    return None


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    os.chdir(SCRIPT_DIR)

    problem = preflight(args)
    if problem:
        print(f"PREFLIGHT FAILED: {problem}. Nothing was run.", flush=True)
        return 2

    out = Path(args.output_dir)
    py = sys.executable

    def export_step() -> int:
        # only wipe a previous CTranslate2 export (checked in preflight)
        if out.exists():
            shutil.rmtree(out)
        return run_cmd([py, "export_ct2.py", "--adapter", ADAPTER_DIR.as_posix(), "--output", str(out)])

    def switch_step() -> int:
        model = switch_config(out)
        print(f"App now uses {model} - restart the app.", flush=True)
        return 0

    steps: list[tuple[str, Callable[[], int]]] = []
    if not args.skip_train:
        steps.append(("TRAIN", lambda: run_cmd([py, "train_lora.py", "--epochs", str(args.epochs), "--lr", str(args.lr)])))
    steps.append(("EXPORT", export_step))
    if not args.quick:
        steps += [
            ("BASELINE", lambda: run_cmd([py, "eval_wer.py", "--model-dir", args.base_model_dir, "--dump", DUMP_BASE])),
            ("FINE-TUNED", lambda: run_cmd([py, "eval_wer.py", "--model-dir", str(out), "--dump", DUMP_FT])),
            ("BOOTSTRAP", lambda: run_cmd([py, "bootstrap.py", DUMP_BASE, DUMP_FT])),
            ("TERM HITS", lambda: run_cmd([py, "term_hits.py", DUMP_BASE, DUMP_FT])),
        ]
    if not args.no_switch:
        steps.append(("SWITCH CONFIG", switch_step))

    if args.quick and not args.no_switch:
        print("WARNING: --quick skips measurement; config will switch without a WER check.", flush=True)

    total = len(steps)
    t0 = time.monotonic()
    for i, (name, fn) in enumerate(steps, start=1):
        print(f"[{i}/{total}] STEP {name}  (elapsed {fmt(time.monotonic() - t0)})", flush=True)
        t = time.monotonic()
        rc = fn()
        print(f"[{i}/{total}] {name} duration {fmt(time.monotonic() - t)}", flush=True)
        if rc != 0:
            code = rc if 0 < rc < 256 else 1
            print(
                f"FAILED at [{i}/{total}] STEP {name} (exit {rc}). "
                f"src/config.yaml untouched. Total elapsed {fmt(time.monotonic() - t0)}.",
                flush=True,
            )
            return code

    print(f"DONE -> {out.resolve()}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
