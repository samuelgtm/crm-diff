"""Verify the local release from a clean Git archive. No package install or network calls."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PY = [sys.executable, "-I", "-B", "-S"]
ENTRY = PY + ["handoff.py"]
EXITS = {"REVIEW": 0, "INVALID": 2, "HOLD": 3, "UNVERIFIED": 4}


def read(file):
    return json.loads(file.read_bytes())


def call(folder, command, code=0):
    result = subprocess.run(command, cwd=folder, stdin=subprocess.DEVNULL, capture_output=True,
                            timeout=150, env=dict(os.environ, GIT_ALLOW_PROTOCOL="file", PYTHONDONTWRITEBYTECODE="1"))
    if result.returncode != code:
        raise RuntimeError(f"{Path(command[0]).name} {' '.join(map(str,command[1:]))} exited "
                           f"{result.returncode}, expected {code}. {result.stderr.decode(errors='replace')[-400:]}")
    return result.stdout


def verify(folder):
    spec = read(folder / "workflow.json")
    expected = read(folder / "docs/example-decision.json")
    example = ENTRY + ["--example"]
    public = ["python", *example[1:]] if ENTRY[0] == sys.executable else example
    assert " ".join(public) in spec["commands"]
    assert json.loads(call(folder, ENTRY + ["--describe"])) == spec
    schema = read(folder / "docs/decision.schema.json")
    assert set(schema["required"]) <= expected.keys() <= schema["properties"].keys()
    assert schema["properties"]["edition"]["const"] == spec["version"] == expected["edition"]
    assert schema["properties"]["schema"]["const"] == expected["schema"] == "revenue-decision/1"
    assert expected["authority"] == "none" and expected["external_actions"] == 0
    assert expected["state"] in schema["properties"]["state"]["enum"]
    assert (folder / "LICENSE").is_file() and (folder / "Handbook.html").is_file()
    for name in ("README.md", "llms.txt"):
        assert "0.4.0" in (folder / name).read_text("utf-8")
    code = EXITS[expected["state"]]
    assert json.loads(call(folder, example, code)) == expected
    assert expected["state"].encode() in call(folder, example + ["--brief"], code)
    agent = json.loads(call(folder, PY + ["agent.py", "example"], code))
    assert agent["decision"] == expected and agent["external_actions"] == 0 and agent["authority"] == "none"
    with tempfile.TemporaryDirectory() as tmp:
        packet = Path(tmp) / "inputs"
        call(folder, ENTRY + ["--init", packet])
        params = []
        (packet / "exports/staged/deals.csv").unlink()
        changed = read(folder / "docs/changed-decision.json")
        assert json.loads(call(folder, ENTRY + ["--folder", packet, *params], EXITS[changed["state"]])) == changed
    call(folder, PY + ["tests/check_commercial.py"])
    call(folder, PY + ["check_deal_replay.py"])
    call(folder, PY + ["check_export_profiles.py"])
    print(spec["workflow"], expected["state"], changed["state"], "archive verified")


def main():
    if not __debug__:
        raise SystemExit("Run without optimization so all assertions execute.")
    if not (ROOT / ".git").exists():
        verify(ROOT)
        return
    with tempfile.TemporaryDirectory(prefix="offline review ") as tmp:
        export = Path(tmp) / "release.zip"
        call(ROOT, ["git", "archive", "--format=zip", "--output", export, "HEAD"])
        work = Path(tmp) / "clean copy"
        with zipfile.ZipFile(export) as archive:
            for member in archive.infolist():
                assert (work / member.filename).resolve().is_relative_to(work) and "\\" not in member.filename
                assert (member.external_attr >> 16) & 0o170000 != 0o120000
            archive.extractall(work)
        verify(work)


if __name__ == "__main__":
    main()
