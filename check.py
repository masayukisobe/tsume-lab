#!/usr/bin/env python3
"""Check a depth-three refutation against a separately trusted JSON enumeration."""

import argparse
import hashlib
import json
from pathlib import Path
import re


ENUM_SCHEMA = "tsume-enumeration-v1"
CERT_SCHEMA = "tsume-no-mate3-v1"
SHA = re.compile(r"[0-9a-f]{64}")
USI = re.compile(r"(?:[1-9][a-i][1-9][a-i]\+?|[RBGSNLP]\*[1-9][a-i])")


class EvidenceError(ValueError):
    def __init__(self, code, message, path=()):
        super().__init__(message)
        self.code = code
        self.path = path


def require(condition, code, message, path=()):
    if not condition:
        raise EvidenceError(code, message, path)


def unique_object(pairs):
    result = {}
    for key, value in pairs:
        require(key not in result, "duplicate_json_key", f"Duplicate JSON key: {key}")
        result[key] = value
    return result


def read_json(raw):
    return json.loads(raw, object_pairs_hook=unique_object)


def object_at(value, name, path=()):
    require(isinstance(value, dict), "bad_object", f"Expected object: {name}", path)
    return value


def move(value, path=()):
    require(isinstance(value, str) and USI.fullmatch(value), "bad_move", f"Invalid USI: {value!r}", path)
    return value


def sha_value(value):
    return isinstance(value, str) and SHA.fullmatch(value) is not None


def state_at(state, path, mode, turn):
    object_at(state, "state", path)
    require(state.get("path") == list(path), "path_mismatch", "State belongs to another move path", path)
    sfen = state.get("sfen")
    fields = sfen.split() if isinstance(sfen, str) else []
    require(len(fields) == 4 and len(fields[0].split("/")) == 9 and fields[3].isdigit(),
            "bad_sfen", "Missing board, turn, hands or move number", path)
    require(fields[1] == turn, "turn_mismatch", f"Expected {turn} at this ply", path)
    ply = state.get("ply_after")
    require(type(ply) is int and ply >= 0, "missing_ply", "Missing absolute ply", path)
    require("history" in state, "missing_history", "History field is absent", path)
    history = state["history"]
    require(sha_value(history) or (mode == "archive_path" and path and history is None),
            "missing_history", "Missing saved history identity", path)
    return fields


def keyed_rows(rows, key, path=()):
    require(isinstance(rows, list), "missing_rows", f"Missing list of {key} rows", path)
    result = {}
    for row in rows:
        object_at(row, key, path)
        label = move(row.get(key), path)
        require(label not in result, "duplicate_row", f"Duplicate {key}: {label}", (*path, label))
        result[label] = row
    return result


class Enumeration:
    def __init__(self, data):
        object_at(data, "enumeration")
        require(data.get("schema") == ENUM_SCHEMA, "bad_enumeration_schema", "Unsupported enumeration schema")
        self.context = object_at(data.get("context"), "context")
        self.mode = self.context.get("history_mode")
        require(self.mode in ("hash_each_state", "archive_path"), "bad_history_mode", "Missing history mode")
        for key in ("rules", "history_method"):
            require(isinstance(self.context.get(key), str) and self.context[key].strip(),
                    "missing_context", f"Missing {key}")
        sources = object_at(self.context.get("sources"), "sources")
        require(sources and all(sha_value(digest) for digest in sources.values()),
                "missing_sources", "Missing source file digests")
        self.root = self.context.get("root")
        root_number = int(state_at(self.root, (), self.mode, "b")[3])
        entry = object_at(self.context.get("entry"), "entry")
        move(entry.get("move"))
        parent = entry.get("parent")
        parent_number = int(state_at(parent, (), self.mode, "w")[3])
        require(parent["ply_after"] + 1 == self.root["ply_after"] and parent_number + 1 == root_number,
                "entry_ply_mismatch", "Saved entry parent and root are not consecutive")
        rows = data.get("nodes")
        require(isinstance(rows, list), "missing_nodes", "Missing trusted node list")
        self.nodes = {}
        for row in rows:
            object_at(row, "enumeration node")
            state = object_at(row.get("state"), "enumeration node state")
            sequence = state.get("path")
            require(isinstance(sequence, list) and len(sequence) <= 4, "bad_path", "Invalid node path")
            path = tuple(move(item) for item in sequence)
            require(path not in self.nodes, "duplicate_node", "Duplicate trusted node", path)
            fields = state_at(state, path, self.mode, "w" if len(path) % 2 else "b")
            require(state["ply_after"] == self.root["ply_after"] + len(path)
                    and int(fields[3]) == root_number + len(path), "node_ply_mismatch", "Wrong ply for node path", path)
            locator = row.get("source")
            require(isinstance(locator, str) and locator.partition("#/")[0] in sources
                    and bool(locator.partition("#/")[2]),
                    "missing_node_source", "Saved record locator is not bound to a source digest", path)
            self.nodes[path] = row
        require(self.node(())["state"] == self.root, "root_mismatch", "Enumeration root state mismatch")
        for path in self.nodes:
            if path:
                parent = path[:-1]
                kind = "evasions" if len(parent) % 2 else "checks"
                require(path[-1] in self.moves(parent, kind), "unbound_saved_edge",
                        "Saved child move is absent from the parent list", path)

    def node(self, path):
        require(path in self.nodes, "missing_saved_node", "No saved state for this path", path)
        return self.nodes[path]

    def moves(self, path, kind):
        listing = self.node(path).get("list")
        require(isinstance(listing, dict) and listing.get("complete") is True
                and listing.get("kind") == kind and isinstance(listing.get("moves"), list),
                "missing_complete_list", f"No complete saved {kind} list", path)
        moves = [move(item, path) for item in listing["moves"]]
        require(len(set(moves)) == len(moves), "duplicate_list_move", f"Duplicate move in {kind} list", path)
        return moves

    def match_state(self, claim, path):
        trusted = self.node(path)["state"]
        state_at(claim, path, self.mode, "w" if len(path) % 2 else "b")
        for field in ("sfen", "ply_after", "history"):
            require(field in claim and claim[field] == trusted[field],
                    f"{field}_mismatch", f"Claim disagrees with saved {field}", path)

    def edge(self, path, usi, after, kind):
        usi = move(usi, path)
        child = (*path, usi)
        require(usi in self.moves(path, kind), "move_not_in_saved_list", f"{usi} absent from saved {kind} list", child)
        self.match_state(after, child)
        return child

    def describe(self, error):
        anchor = error.path
        while anchor not in self.nodes and anchor:
            anchor = anchor[:-1]
        record = self.nodes.get(anchor)
        return {"code": error.code, "path": list(error.path), "message": str(error),
                "saved_anchor": record["state"] if record else self.root,
                "saved_source": record["source"] if record else None}


def check_branch(saved, attack, row, branch):
    attack_path = saved.edge((), attack, row.get("after_attack"), "checks")
    reply_path = saved.edge(attack_path, row.get("reply"), row.get("after_reply"), "evasions")
    terminal = saved.moves(reply_path, "checks")
    branch["reply"] = row["reply"]
    branch["terminal_required"] = len(terminal)
    endings = keyed_rows(row.get("terminal"), "check", reply_path)
    issues = []
    for check in terminal:
        path = (*reply_path, check)
        try:
            require(check in endings, "missing_terminal_evasion", "No saved evasion evidence for this terminal check", path)
            ending = endings[check]
            saved.edge(reply_path, check, ending.get("after_check"), "checks")
            saved.edge(path, ending.get("evasion"), ending.get("after_evasion"), "evasions")
            branch["terminal_covered"] += 1
        except EvidenceError as error:
            issues.append(error)
    for check in sorted(endings.keys() - set(terminal)):
        issues.append(EvidenceError("unexpected_terminal_check", "Claimed terminal check absent from saved list",
                                    (*reply_path, check)))
    if not terminal:
        branch["complete_zero_checks"] = True
    if issues:
        raise issues[0]


def verify(data, certificate):
    saved = Enumeration(data)
    object_at(certificate, "certificate")
    require(certificate.get("schema") == CERT_SCHEMA and type(certificate.get("budget_plies")) is int
            and certificate["budget_plies"] == 3,
            "bad_certificate_schema", "Expected a three-ply refutation certificate")
    context = object_at(certificate.get("context"), "certificate context")
    saved.match_state(context.get("root"), ())
    for key in ("entry", "rules", "history_method", "history_mode", "sources"):
        require(context.get(key) == saved.context[key], "context_mismatch", f"Certificate {key} differs from saved context")
    checks = saved.moves((), "checks")
    rows = keyed_rows(certificate.get("refutations"), "attack")
    report = {"status": "NO_LE3_ARCHIVE", "scope": "trusted_enumeration_structure_only",
              "budget_plies": 3, "root": saved.root, "entry": saved.context["entry"],
              "rules": saved.context["rules"], "history_method": saved.context["history_method"],
              "history_mode": saved.mode, "sources": saved.context["sources"],
              "initial": {"covered": 0, "required": len(checks)},
              "terminal": {"covered": 0, "required": 0}, "branches": [], "first_issue": None}
    for attack in checks:
        branch = {"attack": attack, "terminal_covered": 0, "terminal_required": None}
        try:
            require(attack in rows, "missing_initial_refutation", "No refutation for saved initial check", (attack,))
            check_branch(saved, attack, rows[attack], branch)
            report["initial"]["covered"] += 1
            branch["status"] = "COVERED"
        except EvidenceError as error:
            branch.update(status="UNKNOWN", issue=saved.describe(error))
            if report["first_issue"] is None:
                report["first_issue"] = branch["issue"]
        report["terminal"]["covered"] += branch["terminal_covered"]
        report["terminal"]["required"] += branch["terminal_required"] or 0
        report["branches"].append(branch)
    extras = sorted(rows.keys() - set(checks))
    if extras and report["first_issue"] is None:
        report["first_issue"] = saved.describe(EvidenceError("unexpected_initial_check", "Absent from saved root checks",
                                                             (extras[0],)))
    if report["first_issue"]:
        report["status"] = "UNKNOWN"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--enumeration", required=True, type=Path, help="trusted saved enumeration JSON")
    parser.add_argument("--certificate", required=True, type=Path, help="candidate refutation JSON")
    parser.add_argument("--enumeration-sha256", help="optional independently supplied expected SHA-256")
    args = parser.parse_args()
    try:
        raw = args.enumeration.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        require(args.enumeration_sha256 in (None, digest), "enumeration_digest_mismatch", "Trusted file SHA-256 mismatch")
        result = verify(read_json(raw), read_json(args.certificate.read_bytes()))
        result["enumeration_sha256"] = digest
    except (ValueError, OSError) as error:
        result = {"status": "UNKNOWN", "scope": "trusted_enumeration_structure_only", "first_issue": {
            "code": getattr(error, "code", "input_error"), "path": list(getattr(error, "path", ())),
            "message": str(error)}}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["status"] == "NO_LE3_ARCHIVE" else 1


if __name__ == "__main__":
    raise SystemExit(main())
