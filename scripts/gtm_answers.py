#!/usr/bin/env python3
"""Ask a clean Claude the questions buyers ask, and score which companies it names.

Usage: gtm_answers.py <teardown folder>

Reads aeo/brand.json and aeo/prompts.md in that folder; at most six questions, one sample each.
Running it again keeps the answers it has and only asks questions that failed or changed.
Every question starts a separate Claude Code run on the user's own plan, with web access only.
"""

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SCORER = Path(__file__).resolve().parent / "vendor" / "openaeo" / "score_answers.py"
SUFFIX = " Answer as you would for a user asking this. Search the web if you would normally. End with the URLs you used."
ENGINE = "Claude with web search, one sample per question"


def load_prompts(path):
    if not path.exists():
        return []
    rows = ([c.strip() for c in line.strip().strip("|").split("|")] for line in path.read_text(encoding="utf-8").splitlines())
    return [(row[0], row[1]) for row in rows if len(row) >= 2 and re.fullmatch(r"p\d{2}", row[0]) and row[1]]


def brand_problem(path):
    """What is wrong with brand.json, or None. Checked first: every question costs a Claude run."""
    try:
        brand = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return "aeo/brand.json is missing or isn't valid JSON"
    if not isinstance(brand, dict) or not isinstance(brand.get("brand"), str) or not brand["brand"].strip():
        return "aeo/brand.json needs a brand name"
    if not isinstance(brand.get("competitors", {}), dict):
        return 'aeo/brand.json: competitors must look like {"Name": "domain.com"}'
    return None


def ask_claude(prompt, timeout):
    """(exit code, answer, error) from a Claude run that sees no project files, plugins or memory."""
    binary = shutil.which("claude")
    with tempfile.TemporaryDirectory(prefix="gtm-answers-") as empty:
        try:
            done = subprocess.run([binary, "-p", "--safe-mode", "--tools", "WebSearch,WebFetch",
                                   "--allowedTools", "WebSearch,WebFetch", "--", prompt + SUFFIX],
                                  cwd=empty, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            return -1, "", "no answer within %d seconds" % timeout
    # Claude Code reports some problems, such as a reached limit, on standard output.
    return done.returncode, done.stdout.strip(), (done.stderr.strip() or done.stdout.strip())[-300:] if done.returncode else ""


def run(folder, ask=ask_claude, max_prompts=6, parallel=3, timeout=240):
    started = time.time()
    aeo = Path(folder) / "aeo"
    prompts = load_prompts(aeo / "prompts.md")[:max_prompts]
    result = {"engine": ENGINE, "prompts": len(prompts), "answered": 0, "failed": [], "scored": False,
              "seconds": 0, "error": None}
    if not prompts:
        result["error"] = "no questions found in %s" % (aeo / "prompts.md")
        return result
    result["error"] = brand_problem(aeo / "brand.json")
    if result["error"]:
        return result
    if ask is ask_claude and not shutil.which("claude"):
        result["error"] = "Claude Code command not found; AI answers were not checked"
        return result

    answers = aeo / "answers" / "claude"
    answers.mkdir(parents=True, exist_ok=True)
    asked_file = aeo / "asked.json"  # which question each saved answer belongs to
    asked = json.loads(asked_file.read_text(encoding="utf-8")) if asked_file.exists() else {}
    wanted = dict(prompts)
    for old in answers.glob("*.md"):
        if old.stem not in wanted or asked.get(old.stem) != wanted[old.stem]:
            old.unlink()
    missing = [row for row in prompts if not (answers / (row[0] + ".md")).exists()]

    with ThreadPoolExecutor(max_workers=parallel) as pool:
        replies = list(pool.map(lambda row: ask(row[1], timeout), missing))
    for (name, _), (code, answer, error) in zip(missing, replies):
        if code == 0 and answer:
            (answers / (name + ".md")).write_text(answer + "\n", encoding="utf-8")
        else:
            result["failed"].append({"id": name, "error": error or "empty answer"})
    asked_file.write_text(json.dumps(wanted, indent=2, ensure_ascii=False), encoding="utf-8")
    result["answered"] = len(prompts) - len(result["failed"])

    if not result["answered"]:
        result["error"] = "no answers received"
    else:
        done = subprocess.run([sys.executable, str(SCORER), str(aeo)], capture_output=True, text=True, timeout=120)
        # The scorer ends by asking for hand-made lists and another run; neither applies here.
        (aeo / "score.txt").write_text(done.stdout.split("\nSaved ")[0] + "\n" + done.stderr, encoding="utf-8")
        result["scored"] = done.returncode == 0 and (aeo / "results.json").exists()
        if not result["scored"]:
            result["error"] = "answers saved, but scoring failed; see aeo/score.txt"
    result["seconds"] = round(time.time() - started, 1)
    (aeo / "run.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return result


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1 or args[0].startswith("-"):
        print(__doc__)
        return 2
    result = run(args[0])
    print(json.dumps(result, indent=2))
    if result["scored"]:
        print((Path(args[0]) / "aeo" / "score.txt").read_text(encoding="utf-8"))
    return 0 if result["scored"] else 1


if __name__ == "__main__":
    sys.exit(main())
