"""Targeted fault-seeding audit, run only on isolated temporary skill copies."""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
MUTANTS=[
    ("local_ai.py",'if not all(data[k].startswith("https://") for k in ("licenseUrl","sourceUrl")):',"if False:"),
    ("local_ai.py","env={name:os.environ[name] for name in allowed if name in os.environ}","env=os.environ.copy()"),
    ("local_ai.py","if not any(all(data.get(k)==entry.get(k) for k in fields) for entry in TRUSTED_MODELS):","if False:"),
]

def main():
    baseline=subprocess.run([sys.executable,"-m","unittest","discover","-s",str(ROOT/"tests")],capture_output=True,text=True)
    if baseline.returncode:
        print(baseline.stderr);return 2
    survived=[]
    with tempfile.TemporaryDirectory(prefix="cas-mutation-") as tmp:
        copy=Path(tmp)/"extensions"/"cas-local-ai"
        shutil.copytree(ROOT,copy,ignore=shutil.ignore_patterns("__pycache__",".github"))
        shutil.copytree(ROOT.parents[1]/"character-asset-studio",Path(tmp)/"character-asset-studio",
                        ignore=shutil.ignore_patterns("__pycache__",".github"))
        for file,old,new in MUTANTS:
            path=copy/"scripts"/file
            original=path.read_text()
            if original.count(old)!=1:
                raise ValueError(f"mutation target no longer unique: {file}: {old}")
            changed=original.replace(old,new,1)
            compile(changed,str(path),"exec")
            path.write_text(changed)
            try:
                result=subprocess.run([sys.executable,"-B","-m","unittest","discover","-s",str(copy/"tests")],
                                      capture_output=True,text=True,timeout=60)
            finally:
                path.write_text(original)
            # A failing assertion or error in an otherwise complete suite kills a mutant.
            killed=result.returncode!=0 and "Ran " in result.stderr and "FAILED (" in result.stderr
            print(("KILLED" if killed else "SURVIVED/INVALID"),file,old,flush=True)
            if not killed: survived.append((file,old))
    print(f"{len(MUTANTS)-len(survived)}/{len(MUTANTS)} targeted mutants killed")
    return int(bool(survived))

if __name__=="__main__":
    raise SystemExit(main())
