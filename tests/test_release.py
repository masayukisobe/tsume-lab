"""Exercise the real CLI with structural-only synthetic data, never a composition."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = {".gitignore", "LICENSE", "README.md", "check.py",
          "notes/published-works.md", "tests/test_release.py",
          "skills/explore-tsume-composition/SKILL.md",
          "skills/explore-tsume-composition/references/ordinary-tsume-rules.md", ".gitmodules", "usi_mate.py"}

PUBLIC |= {
    'notes/verification-replays.md',
    'notes/README.md',
    'notes/primitives.md',
    'notes/principles/label-workflow.md',
    'notes/principles/layer-loops.md',
    'notes/principles/semantic-roles.md',
    'notes/works/ambergris.md',
    'notes/works/amphisbaina.md',
    'notes/works/asuka.md',
    'notes/works/atlantis.md',
    'notes/works/binbogris.md',
    'notes/works/coughing.md',
    'notes/works/douemon.md',
    'notes/works/drop-gate.md',
    'notes/works/finale.md',
    'notes/works/ginga-babel.md',
    'notes/works/heaven-earth.md',
    'notes/works/hemiola.md',
    'notes/works/inoue-revision.md',
    'notes/works/ionization.md',
    'notes/works/kasumi.md',
    'notes/works/keihei-yoshida-525.md',
    'notes/works/kins191.md',
    'notes/works/kins54.md',
    'notes/works/kinshoukei-47.md',
    'notes/works/kotobuki.md',
    'notes/works/kyo-no-yume.md',
    'notes/works/microcosmos.md',
    'notes/works/moving-interpose.md',
    'notes/works/musou05-convergence.md',
    'notes/works/new-world.md',
    'notes/works/old-clock-ii.md',
    'notes/works/omotesando.md',
    'notes/works/polka.md',
    'notes/works/sera-02.md',
    'notes/works/setsugekka.md',
    'notes/works/shin-ogizume.md',
    'notes/works/shin-toukagen.md',
    'notes/works/silver-shield.md',
    'notes/works/tajima-recursive-pawns.md',
    'notes/works/tajima743.md',
    'notes/works/tengetsumai.md',
    'notes/works/toukagen-revision.md',
    'notes/works/yayoi.md',
    'notes/works/yoshida-relay-385.md',
}

def sample():
    steps = ["1a1b", "2a2b", "1b1c", "2b2c"]
    states = [
        dict(path=steps[:p], sfen=f"9/9/9/9/9/9/9/9/9 {'wb'[p%2 == 0]} - {p+2}",
             ply_after=p+1, history=sha256(bytes([p])).hexdigest())
        for p in range(5)
    ]
    parent = dict(path=[], sfen="9/9/9/9/9/9/9/9/9 w - 1", ply_after=0,
                  history=sha256(b"parent").hexdigest())
    context = dict(root=states[0], entry=dict(parent=parent, move="3a3b"),
                   rules="Synthetic placeholders; no board legality implied",
                   history_method="synthetic digest labels", history_mode="hash_each_state",
                   sources={"synthetic": sha256(b"synthetic").hexdigest()})
    enum = dict(schema="tsume-enumeration-v1", context=context, nodes=[
        {"state": s, "source": f"synthetic#/nodes/{p}", "list": {
            "kind": "evasions" if p % 2 else "checks", "complete": True,
            "moves": steps[p:p+1]}}
        for p, s in enumerate(states)])
    cert = dict(schema="tsume-no-mate3-v1", budget_plies=3, context=context, refutations=[
        dict(attack=steps[0], after_attack=states[1], reply=steps[1], after_reply=states[2],
             terminal=[dict(check=steps[2], after_check=states[3], evasion=steps[3], after_evasion=states[4])])])
    return enum, deepcopy(cert)

def main():
    with tempfile.TemporaryDirectory() as td:
        d = Path(td); ep = d / "enumeration.json"; cp = d / "certificate.json"
        def check(e, c, expected, issue=None, override=None):
            raw = json.dumps(e).encode(); ep.write_bytes(raw); cp.write_text(json.dumps(c))
            x = subprocess.run([sys.executable, "-B", str(ROOT/"check.py"),
                                "--enumeration", str(ep), "--certificate", str(cp),
                                "--enumeration-sha256", override or sha256(raw).hexdigest()],
                               capture_output=True, text=True)
            y = json.loads(x.stdout)
            assert y["status"] == expected and x.returncode == int(expected == "UNKNOWN"), y
            if issue:
                assert y["first_issue"]["code"] == issue, y
            else:
                assert y["initial"] == y["terminal"] == {"covered": 1, "required": 1}, y
        e,c=sample();check(e,c,"NO_LE3_ARCHIVE")
        e,c=sample();c["refutations"].clear();check(e,c,"UNKNOWN","missing_initial_refutation")
        e,c=sample();c["refutations"][0]["terminal"].clear();check(e,c,"UNKNOWN","missing_terminal_evasion")
        e,c=sample();c["refutations"][0]["after_reply"]["history"]="0"*64;check(e,c,"UNKNOWN","history_mismatch")
        e,c=sample();e["nodes"][2]["list"]["complete"]=False;check(e,c,"UNKNOWN","missing_complete_list")
        e,c=sample();check(e,c,"UNKNOWN","enumeration_digest_mismatch","0"*64)
        print("CLI: 1 positive + 5 fail-closed controls passed")
        mock = d / "mock-engine"
        mock.write_text("#!" + sys.executable + "\n"
                        "import sys\n"
                        "for line in sys.stdin:\n"
                        " if line.strip() == 'usi': print('usiok', flush=True)\n"
                        " if line.strip() == 'isready': print('readyok', flush=True)\n"
                        " if line.startswith('position'): assert line.rstrip().endswith(' moves 7g7f')\n"
                        " if line.startswith('go mate '): print('checkmate ' + ('timeout' if line.strip().endswith(' 2') else '7g7f'), flush=True)\n"
                        " if line.strip() == 'quit': break\n")
        mock.chmod(0o700)
        for ms,status in (("1","ENGINE_REPORT"),("2","UNKNOWN")):
            run = subprocess.run([sys.executable, "-B", str(ROOT/"usi_mate.py"), "--engine", str(mock),
                "--sfen", "9/9/9/9/9/9/9/9/9 b - 1", "--move", "7g7f", "--ms", ms],
                capture_output=True,text=True)
            assert json.loads(run.stdout)["status"] == status and run.returncode == int(status == "UNKNOWN")
        print("USI adapter: mock positive, ordered history, timeout")

        subprocess.run(["git","init","-q",str(d)],check=True)
        for member in PUBLIC:
            p=d/member;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes((ROOT/member).read_bytes())
        for member in ["compositions/draft.md","notes/private.md","notes/sample.sfen","tests/proof.json",
                       "out/result.log","header.kif","archive.zip",".env","analysis.md","original-works/draft.md"]:
            p=d/member;p.parent.mkdir(parents=True,exist_ok=True);p.touch()
        subprocess.run(["git","-C",str(d),"add","--all"],check=True)
        files=set(subprocess.check_output(["git","-C",str(d),"ls-files"],text=True).splitlines())
        assert files == PUBLIC, files
        print("Release: exact 55-file allowlist; ten private-pattern controls excluded")

if __name__ == "__main__":
    main()
