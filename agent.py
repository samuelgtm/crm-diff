"""Local, machine-readable entry point for a revenue review. Python 3.12."""
import argparse
import csv
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parent
TOOL = "crm-diff"
EXITS = {"INVALID": 2, "HOLD": 3, "UNVERIFIED": 4, "REVIEW": 0}
LIMIT = 8 * 1024 * 1024


class Problem(Exception):
    def __init__(self, code, remedy, **details):
        self.data = dict(state="INVALID", reason=code, next=remedy, **details)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise Problem("ARGUMENTS", "Run describe for commands and required parameters.")


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate key")
    return obj


def reject_number(_):
    raise ValueError("non-finite number")


def decode(data):
    return json.loads(data, object_pairs_hook=unique, parse_constant=reject_number)


def read(path):
    if not path.is_file() or path.resolve() != path or path.stat().st_size > LIMIT:
        raise Problem("INPUT_FILE", "Use regular local files under 8 MiB. Check describe for the input list.")
    return path.read_bytes()


def absolute(value):
    return Path(os.path.abspath(value))


def destination(path, suffix):
    path = absolute(path)
    if (path.suffix.lower() != suffix or path.resolve() != path or path.is_relative_to(ROOT)
            or not path.parent.is_dir() or path.exists() or any((p / ".git").exists() for p in path.parents)):
        raise Problem("OUTPUT_PATH", "Choose a new private " + suffix + " file outside the project.")
    return path


def write(path, data, suffix):
    target = destination(path, suffix)
    with os.fdopen(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY |
                           getattr(os, "O_BINARY", 0), 0o600), "wb") as stream:
        stream.write(data)


def record(**values):
    return dict(schema="revenue-agent/1", tool=TOOL, authority="none", external_actions=0, **values)


def run_engine(spec, args, mode):
    if (ROOT / "handoff.py").is_file():
        command = [sys.executable, "-I", "-B", "-S", str(ROOT / "handoff.py")]
    else:
        os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
        node = shutil.which("node")
        if not node:
            raise Problem("RUNTIME", "Install the runtime listed by describe.")
        command = [node, str(ROOT / "handoff.mjs")]
    proc = subprocess.run(command + args, cwd=ROOT, stdin=subprocess.DEVNULL,
                          capture_output=True, timeout=120)
    try:
        result = decode(proc.stdout)
        if (isinstance(result, dict) and result.get("schema") == "revenue-decision/1"
                and result.get("workflow") == spec["workflow"] and result.get("mode") == mode
                and result.get("authority") == "none" and result.get("external_actions") == 0
                and result.get("edition") == spec["version"] and result.get("state") in EXITS
                and EXITS[result["state"]] == proc.returncode):
            return record(state=result["state"], decision=result, owner=result["owner"],
                          next=result["next"], reason=result.get("reason", "REVIEW_REQUIRED"))
    except (ValueError, TypeError):
        pass
    raise Problem("ENGINE_OUTPUT", "Check the runtime and native handoff command in describe.")


def snapshot(folder, spec):
    files = {}
    size = 0
    for name in spec["inputs"]:
        try:
            files[name] = read(folder / name)
        except (Problem, OSError):
            raise Problem("INPUT_FILE", "Restore the required file from the same export.", file=name)
        size += len(files[name])
        if size > 32 * 1024 * 1024:
            raise Problem("SIZE", "Use a complete smaller scope with matching controls.")
    return files


CSV_FIELDS = {'exports/source/accounts.csv': ['branch_id',
                                 'parent_id',
                                 'company',
                                 'domain',
                                 'owner',
                                 'postal_code'],
 'exports/source/contacts.csv': ['contact_id', 'branch_id'],
 'exports/source/deals.csv': ['deal_id',
                              'branch_id',
                              'contact_id',
                              'amount',
                              'currency',
                              'stage',
                              'opened_on'],
 'exports/staged/accounts.csv': ['branch_id',
                                 'parent_id',
                                 'company',
                                 'domain',
                                 'owner',
                                 'postal_code'],
 'exports/staged/contacts.csv': ['contact_id', 'branch_id'],
 'exports/staged/deals.csv': ['deal_id',
                              'branch_id',
                              'contact_id',
                              'amount',
                              'currency',
                              'stage',
                              'opened_on']}
ALIASES = {'amount': ['Deal Amount'],
 'branch_id': ['Associated Company IDs', 'Account ID', 'Company ID', 'Site ID'],
 'company': ['Company Name', 'Account Name', 'Name'],
 'contact_id': ['Primary Contact ID', 'Associated Contact IDs', 'Contact Record ID'],
 'currency': ['Currency ISO Code', 'Deal currency'],
 'deal_id': ['Record ID', 'Opportunity ID', 'Deal Record ID', 'Id'],
 'domain': ['Website', 'Company domain name'],
 'opened_on': ['Created Date', 'Create Date'],
 'owner': ['Company owner ID', 'Owner ID'],
 'parent_id': ['Parent Company ID', 'Parent Account ID'],
 'postal_code': ['Billing Postal Code', 'Zip Code'],
 'stage': ['Deal Stage', 'Stage Name']}


def normal(name):
    return "".join(c for c in name.casefold() if c.isalnum())


def columns(files, name):
    default = CSV_FIELDS[name]
    table = Path(name).stem
    if name.startswith("exports/"):
        config = decode(files["map.json"])[name.split("/")[1]]["columns"][table]
        return {config[key]: key for key in default}
    if name.startswith("tables/"):
        config = decode(files["tables/columns.json"])["tables"][table]
        return {config[key]: key for key in default}
    return {key: key for key in default}


def reader(data):
    return csv.reader(io.StringIO(data.decode("utf-8-sig"), newline=""), strict=True)


def headers(rows, name):
    head = next(rows, [])
    keys = {normal(k) for k in head}
    if not head or "" in keys or len(keys) != len(head) or any(len(k) > 200 for k in head):
        raise Problem("HEADERS", "Remove empty, duplicate or ambiguous column names.", file=name)
    return head


def suggest(files, tool):
    tables, issues = {}, []
    for name in CSV_FIELDS:
        head = headers(reader(files[name]), name)
        fields = {}
        for target, key in columns(files, name).items():
            labels = {normal(x) for x in [target, key] + ALIASES.get(key, [])}
            hits = [h for h in head if normal(h) in labels]
            fields[target] = hits[0] if len(hits) == 1 else None
            if len(hits) != 1:
                issues.append(dict(file=name, field=target, reason="AMBIGUOUS" if hits else "MISSING"))
        for field, src in fields.items():
            if src and list(fields.values()).count(src) > 1:
                issues.append(dict(file=name, field=field, reason="SHARED_SOURCE"))
        tables[name] = dict(fields=fields, ignore=[x for x in head if x not in fields.values()])
    return dict(schema="revenue-columns/1", tool=tool, authority="none", external_actions=0,
                state="HOLD", approved=False, tables=tables, issues=issues,
                next="Review source names, units and ignored columns. Resolve gaps and set approved to true.")


def project(files, mapping, tool):
    tables = mapping["tables"]
    if (mapping.get("schema") != "revenue-columns/1" or mapping.get("tool") != tool
            or mapping.get("approved") is not True or set(tables) != set(CSV_FIELDS)):
        raise Problem("PROFILE", "Review and approve a complete column profile for this tool.")
    out = files.copy()
    for name, table in tables.items():
        rows = reader(files[name])
        head = headers(rows, name)
        names = list(columns(files, name))
        fields, ignore = table["fields"], table["ignore"]
        if (not isinstance(ignore, list) or set(fields) != set(names)
                or sorted(list(fields.values()) + ignore) != sorted(head)):
            raise Problem("DRIFT", "Run map again. Map or explicitly ignore each header once.", file=name)
        indexes = [head.index(fields[k]) for k in names]
        buf = io.StringIO(newline="")
        writer = csv.writer(buf, lineterminator="\r\n")
        writer.writerow(names)
        for number, row in enumerate(rows, 2):
            if len(row) != len(head) or any("\0" in v for v in row):
                raise Problem("ROW_WIDTH", "Check quoting and field count.", file=name, field=str(number))
            writer.writerow([row[i] for i in indexes])
        out[name] = buf.getvalue().encode("utf-8")
    return out



def packet_id(spec, files, profile):
    parts = [TOOL, spec["version"], {k: hashlib.sha256(v).hexdigest() for k, v in files.items()},
             hashlib.sha256(profile).hexdigest() if profile is not None else None]
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()


def preflight(spec, args):
    """Check the whole input list before review. Only expected paths and counts leave this step."""
    folder = absolute(args.folder)
    files, inventory, issues = {}, {}, []
    size = 0

    def flag(name, code, next_step, field=""):
        issues.append(dict(file=name, field=field, reason=code, next=next_step))

    for name, example in spec["inputs"].items():
        try:
            data = read(folder / name)
        except (Problem, OSError):
            flag(name, "INPUT_FILE", "Restore the regular file for the same cutoff. Check size and access.")
            continue
        size += len(data)
        if size > 32 * 1024 * 1024:
            flag(name, "SIZE", "Choose a smaller complete scope with matching controls.")
            continue
        files[name] = data
        inventory[name] = {}
        if not data.strip():
            flag(name, "EMPTY", "Supply a complete export, including its required header or control fields.")
        elif name.endswith(".json"):
            try:
                doc, template = decode(data), decode(read(ROOT / example))
                if not isinstance(doc, dict) or doc.get("schema") != template.get("schema"):
                    flag(name, "CONTRACT", "Check the document type and schema version against describe.")
                elif "schema" not in template and set(doc) != set(template):
                    flag(name, "FIELDS", "Reconcile the control fields against the template.")
            except (ValueError, RecursionError):
                flag(name, "JSON", "Check JSON formatting, duplicate fields and finite numbers.")
    for name in CSV_FIELDS:
        if name not in files or not files[name].strip():
            continue
        try:
            rows = reader(files[name])
            head = headers(rows, name)
            count = 0
            for count, row in enumerate(rows, 1):
                if len(row) != len(head) or any("\0" in cell for cell in row):
                    flag(name, "ROW_WIDTH", "Check field count and quoting at the listed logical row.", str(count + 1))
                    break
            else:
                inventory[name]["rows"] = count
                if not args.mapping and head != list(columns(files, name)):
                    flag(name, "HEADERS", "Use map to review column names and order, then pass an approved profile.")
        except (csv.Error, UnicodeError, Problem):
            flag(name, "CSV", "Use a UTF-8 comma-separated export with distinct, nonempty headers.")
        except (KeyError, ValueError, TypeError, AttributeError, RecursionError):
            flag(name, "COLUMNS", "Restore the matching column definitions for this export.")
    profile = None
    if args.mapping and not issues:
        try:
            profile = read(absolute(args.mapping))
            project(files, decode(profile), TOOL)
        except (Problem, OSError, ValueError, KeyError, TypeError, AttributeError, csv.Error, RecursionError):
            flag("mapping", "PROFILE", "Rebuild and approve the profile for these exact headers.")
    ready = not issues
    return record(state="READY" if ready else "UNVERIFIED", check="packet/1", edition=spec["version"],
                  owner=spec["reviewer"], files=inventory, issues=issues, required=len(spec["inputs"]),
                  coverage=dict(scope="structure_only", identity="unchecked", completeness="unverified",
                                signoff=False),
                  packet_sha256=packet_id(spec, files, profile) if ready else None,
                  reason="STRUCTURE_CHECKED" if ready else "CHECK_INPUTS",
                  next="Run the review with the required controls. Readiness covers structure only." if ready
                  else "Resolve all reported file issues and repeat preflight.")


def guarded_run(spec, args):
    if not getattr(args, "expect", None):
        return evaluate(spec, args)
    receipt = decode(read(absolute(args.expect)))
    if (receipt.get("check") != "packet/1" or receipt.get("tool") != TOOL
            or receipt.get("edition") != spec["version"] or receipt.get("state") != "READY"):
        raise Problem("PREFLIGHT", "Use a ready preflight from this tool and edition.")
    folder = absolute(args.folder)
    files = snapshot(folder, spec)
    profile = read(absolute(args.mapping)) if args.mapping else None
    key = packet_id(spec, files, profile)
    if key != receipt.get("packet_sha256"):
        raise Problem("CHANGED", "Inputs or mapping changed. Review the export and run preflight again.")
    # Review the exact checked bytes, including the mapping, even if a source file is replaced.
    with tempfile.TemporaryDirectory(prefix="checked-") as tmp:
        stage = Path(tmp) / "inputs"
        for name, data in files.items():
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
        options = argparse.Namespace(**vars(args))
        options.folder = str(stage)
        if profile is not None:
            options.mapping = str(Path(tmp) / "profile.json")
            Path(options.mapping).write_bytes(profile)
        result = evaluate(spec, options)
    if files != snapshot(folder, spec) or (profile is not None and read(absolute(args.mapping)) != profile):
        raise Problem("CHANGED", "The export changed during review. Use one frozen packet.")
    result["packet_sha256"] = key
    return result


def evaluate(spec, args):
    if args.command == "example":
        return run_engine(spec, ["--example"], "example")
    params = {k: getattr(args, k) for k in ("slots", "at") if getattr(args, k) is not None}
    if set(params) != set(spec["parameters"]):
        raise Problem("PARAMETERS", "Pass exactly the required controls.", required=spec["parameters"])
    flags = [arg for k, v in params.items() for arg in ("--" + k, v)]
    folder = absolute(args.folder)
    if not args.mapping:
        return run_engine(spec, ["--folder", str(folder)] + flags, "supplied")
    files = snapshot(folder, spec)
    profile = read(absolute(args.mapping))
    with tempfile.TemporaryDirectory(prefix="mapped-") as tmp:
        for name, data in project(files, decode(profile), TOOL).items():
            dest = Path(tmp) / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(data)
        result = run_engine(spec, ["--folder", tmp] + flags, "supplied")
    if files != snapshot(folder, spec) or profile != read(absolute(args.mapping)):
        raise Problem("CHANGED", "Freeze the export and mapping, then repeat the review.")
    result["mapping_sha256"] = hashlib.sha256(profile).hexdigest()
    result["source_sha256"] = {n: hashlib.sha256(b).hexdigest() for n, b in files.items()}
    return result


def flatten(obj, prefix=()):
    if isinstance(obj, dict) and obj:
        return {k: v for key, val in obj.items() for k, v in flatten(val, prefix + (key,)).items()}
    return {prefix: obj}


def compare(args, spec):
    a, b = [decode(read(absolute(x))) for x in (args.before, args.after)]
    mapped = a.get("mapping_sha256") != b.get("mapping_sha256")
    a, b = [x.get("decision", x) for x in (a, b)]
    for x in (a, b):
        if not (isinstance(x, dict) and x.get("schema") == "revenue-decision/1"
                and x.get("workflow") == spec["workflow"] and x.get("edition") == spec["version"]
                and x.get("state") in ("REVIEW", "HOLD") and x.get("authority") == "none"
                and x.get("external_actions") == 0 and isinstance(x.get("facts"), dict)
                and x.get("mode") in ("supplied", "example") and x.get("input_sha256")):
            raise Problem("RECEIPT", "Use two completed reviews from this tool and edition.")
    if a["mode"] != b["mode"] or a["facts"].get("currency") != b["facts"].get("currency"):
        raise Problem("SCOPE", "Compare matching modes and currencies.")
    left, right = (flatten(x["facts"]) for x in (a, b))
    changes = []
    for key in sorted(left.keys() | right.keys()):
        old, new = left.get(key), right.get(key)
        kind = "added" if key not in left else "removed" if key not in right else "changed"
        if kind == "changed" and old == new and type(old) is type(new):
            continue
        row = dict(field=list(key), kind=kind, before=old, after=new)
        if type(old) is type(new) is int:
            row["delta"] = new - old
        changes.append(row)
    return record(state="COMPARED", before=a["state"], after=b["state"], changes=changes,
                  inputs=[a["input_sha256"], b["input_sha256"]],
                  mapping_changed=mapped,
                  next="Check period, controls, scope and owner before interpreting differences.")


def action_csv(result):
    buf = io.StringIO(newline="")
    writer = csv.writer(buf)
    writer.writerow(["tool", "state", "owner", "file", "field", "reason", "indicator", "value", "next"])
    facts = result.get("decision", {}).get("facts", {})
    signal = "population_issues" if "population_issues" in facts else ""
    value = json.dumps(facts[signal], sort_keys=True) if signal else ""
    for item in result.get("issues") or [result]:
        row = [TOOL, result["state"], result.get("owner", ""), item.get("file", ""),
               item.get("field", ""), item.get("reason", "REVIEW_REQUIRED"), signal, value, item.get("next", result.get("next", ""))]
        writer.writerow(["'" + v if v.lstrip().startswith(("=", "+", "-", "@")) and v != value else v for v in row])
    return buf.getvalue().encode("utf-8")


def main():
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = Parser(allow_abbrev=False)
    sub = parser.add_subparsers(dest="command", required=True, parser_class=Parser)
    sub.add_parser("describe")
    sub.add_parser("init").add_argument("folder")
    sub.add_parser("example")
    run = sub.add_parser("run", allow_abbrev=False)
    run.add_argument("folder")
    run.add_argument("--at")
    run.add_argument("--slots")
    run.add_argument("--expect", help="Require a matching READY preflight receipt.")
    run.set_defaults(mapping=None)
    check = sub.add_parser("preflight", allow_abbrev=False, help="List structural input gaps without running the review.")
    check.add_argument("folder")
    check.set_defaults(mapping=None)
    if CSV_FIELDS:
        run.add_argument("--map", dest="mapping")
        check.add_argument("--map", dest="mapping")
        sub.add_parser("map").add_argument("folder")
    diff = sub.add_parser("compare")
    diff.add_argument("before")
    diff.add_argument("after")
    for name in ("run", "example", "compare", "map", "preflight"):
        if name in sub.choices:
            sub.choices[name].add_argument("--save")
            if name != "compare":
                sub.choices[name].add_argument("--actions")
    args = parser.parse_args()
    spec = decode(read(ROOT / "workflow.json"))
    if args.command == "describe":
        return record(state="DESCRIBED", commands=list(sub.choices), contract=spec)
    if args.command == "init":
        dest = absolute(args.folder)
        if dest.exists() or dest.is_relative_to(ROOT) or dest.resolve() != dest:
            raise Problem("FOLDER", "Choose a new folder outside this project.")
        dest.mkdir()
        for name, src in spec["inputs"].items():
            target = dest / name
            target.parent.mkdir(exist_ok=True, parents=True)
            with target.open("xb") as out:
                out.write(read(ROOT / src))
        return record(state="COPIED", fictional=True, files=list(spec["inputs"]))
    for name, suffix in (("save", ".json"), ("actions", ".csv")):
        if getattr(args, name, None):
            destination(getattr(args, name), suffix)
    try:
        if args.command == "preflight":
            result = preflight(spec, args)
        elif args.command == "map":
            result = suggest(snapshot(absolute(args.folder), spec), TOOL)
        elif args.command == "compare":
            result = compare(args, spec)
        else:
            result = guarded_run(spec, args)
    except Problem as error:
        if error.data["reason"] in ("CHANGED", "INPUT_FILE"):
            error.data["state"] = "UNVERIFIED"
        result = record(owner=spec["reviewer"], **error.data)
    except (OSError, ValueError, TypeError, KeyError, csv.Error, AttributeError, RecursionError):
        result = record(state="INVALID", owner=spec["reviewer"], reason="FORMAT", next=spec["recovery"])
    if getattr(args, "actions", None):
        write(args.actions, action_csv(result), ".csv")
    if args.save:
        write(args.save, (json.dumps(result, indent=2, sort_keys=True) + "\n").encode(), ".json")
    return result


if __name__ == "__main__":
    try:
        response = main()
    except Problem as error:
        response = record(**error.data)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError, subprocess.SubprocessError):
        response = record(state="INVALID", reason="LOCAL_INPUT", next="Check input format, runtime and paths.")
    print(json.dumps(response, sort_keys=True))
    raise SystemExit(EXITS.get(response["state"], 0))
