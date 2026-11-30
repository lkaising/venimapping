# ------------------------------------------------------------------------------
#  Filename: run.py
#
#  Purpose:  Starts or resumes the harness run of one step with no person
#            present. The step folder holds the step config, its prompts, and
#            its settings file.
#
#  Usage:    python3 docs/architecture/image-acquisition-harness/core/run.py
#            <step folder> [--settings <file>] [--stop-before <kind>]
#            The same command resumes a stopped or interrupted run.
#
#  Copyright (C) 2026 Logan Kaising.  All rights reserved.
# ------------------------------------------------------------------------------

from __future__ import annotations

import argparse
import signal
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import stepconfig  # noqa: E402
from core.runner import Runner  # noqa: E402


def interrupted(signum, frame) -> None:
    raise KeyboardInterrupt(f"signal {signum}")


def main() -> int:
    parser = argparse.ArgumentParser(description="Runs the harness of a step.")
    parser.add_argument("step", type=Path,
                        help="the step folder, for example "
                             "docs/architecture/image-acquisition-step-1")
    parser.add_argument("--settings", type=Path,
                        help="the settings file; the default is the one that "
                             "the step config names")
    parser.add_argument("--stop-before", default="",
                        help="stop the run before the first stage of this "
                             "kind, for a rehearsal")
    args = parser.parse_args()
    step = stepconfig.load(args.step)
    # The stage kinds come from the step, so argparse cannot list them.
    choices = ["", *step.kinds]
    if args.stop_before not in choices:
        parser.error(f"argument --stop-before: invalid choice: "
                     f"{args.stop_before!r} (choose from "
                     f"{', '.join(map(repr, choices))})")
    signal.signal(signal.SIGTERM, interrupted)
    return Runner(step, args.settings or step.settings_file,
                  args.stop_before).run()


if __name__ == "__main__":
    sys.exit(main())
