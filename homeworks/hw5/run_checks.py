#!/usr/bin/env python3
import argparse
import json
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile


PROPERTIES = ("no_error", "ack_origin", "idle_origin", "response", "recurrent_ack")
VARIANTS = {"original": [], "repaired": ["-DREPAIRED"], "unsafe": ["-DUNSAFE"]}


def run(command, cwd, log):
    result = subprocess.run(command, cwd=cwd, text=True, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, timeout=120)
    log.write_text("$ " + shlex.join(command) + "\n" + result.stdout, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(f"Command failed ({result.returncode}): {log}")
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parent / "results")
    args = parser.parse_args()
    for tool in ("spin", "cc"):
        if not shutil.which(tool):
            parser.error(f"Required tool not found: {tool}")
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    destination = Path(tempfile.mkdtemp(prefix="run-", dir=output))
    source = Path(__file__).resolve().with_name("protocol.pml")
    records = []
    run(["spin", "-V"], destination, destination / "spin-version.log")
    run(["cc", "--version"], destination, destination / "cc-version.log")
    for variant, defines in VARIANTS.items():
        for prop in PROPERTIES:
            directory = destination / variant / prop
            directory.mkdir(parents=True)
            shutil.copyfile(source, directory / "protocol.pml")
            run(["spin", *defines, "-a", "protocol.pml"], directory, directory / "generate.log")
            run(["cc", "-O2", "-DNOREDUCE", "-o", "pan", "pan.c"], directory,
                directory / "compile.log")
            text = run(["./pan", "-a", "-b", "-m10000", "-w18", "-N", prop],
                       directory, directory / "verify.log")
            match = re.search(r"errors:\s*(\d+)", text)
            if not match or any(message in text.lower() for message in
                                    ("max search depth too small", "out of memory")):
                raise RuntimeError(f"Incomplete verification: {directory / 'verify.log'}")
            errors = int(match.group(1))
            warnings = [line.lower() for line in text.splitlines()
                        if "warning:" in line.lower()]
            if any(line != "warning: search not completed" or errors == 0
                   for line in warnings):
                raise RuntimeError(f"Verification warning: {directory / 'verify.log'}")
            if errors and not ("acceptance cycle" in text or "assertion violated" in text):
                raise RuntimeError(f"Unexpected verification error: {directory / 'verify.log'}")
            expected = not ((variant != "repaired" and prop in ("response", "recurrent_ack"))
                            or (variant == "unsafe" and prop == "no_error"))
            trails = list(directory.glob("*.trail"))
            if errors:
                if not trails:
                    raise RuntimeError(f"Missing counterexample: {directory}")
                run(["spin", *defines, "-t", "-p", "-g", "-k", trails[0].name,
                     "protocol.pml"], directory, directory / "trace.log")
            passed = errors == 0
            records.append({"variant": variant, "property": prop, "holds": passed,
                            "expected": expected, "errors": errors,
                            "log": str((directory / "verify.log").relative_to(destination)),
                            "trace": str((directory / "trace.log").relative_to(destination))
                            if errors else None})
            print(f"{variant:8} {prop:14} {'TRUE' if passed else 'FALSE'}")
            for generated in directory.glob("pan*"):
                generated.unlink()
    (destination / "summary.json").write_text(
        json.dumps(records, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Results: {destination}")
    if any(record["holds"] != record["expected"] for record in records):
        raise SystemExit("Unexpected model-checking result; inspect logs")


if __name__ == "__main__":
    main()
