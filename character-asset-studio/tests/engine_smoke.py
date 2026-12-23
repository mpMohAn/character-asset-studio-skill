"""Optional real Godot headless smoke test using a synthetic approved atlas."""
import shutil
import subprocess
from pathlib import Path
from test_atlas import AtlasTests, atlas


def main():
    executable=shutil.which("godot") or shutil.which("godot4")
    if not executable:
        raise SystemExit("Godot not installed; engine acceptance NOT run")
    fixture=AtlasTests()
    fixture.setUp()
    try:
        fixture.sample()
        output=fixture.root/"engine-atlas"
        atlas.pack(fixture.manifest,output,max_size=64,previews=True)
        result=subprocess.run([executable,"--headless","--script",str(Path(__file__).with_name("godot_smoke.gd").resolve()),
                               "--",str(output)],capture_output=True,text=True,timeout=30)
        print(result.stdout)
        if result.stderr:
            print(result.stderr)
        return int(result.returncode!=0 or "CAS_GODOT_SMOKE_PASS" not in result.stdout or "SCRIPT ERROR" in result.stderr)
    finally:
        fixture.doCleanups()

if __name__=="__main__":
    raise SystemExit(main())
