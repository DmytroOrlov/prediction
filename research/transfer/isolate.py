"""Launch the reader independently of any installed or repository packages."""
from pathlib import Path
from tempfile import TemporaryDirectory
import shutil
import subprocess
import sys
from .algebra import check
from .isolated import OUTPUTS

RUNTIME = ("__init__", "reader", "algebra", "arithmetic", "storage", "dynamics", "ledger", "grades", "witness", "isolated")


def execute(folder, verify=False):
    with TemporaryDirectory() as tmp:
        root = Path(tmp)
        package = root / "runtime"
        package.mkdir()
        for mod in RUNTIME:
            name = mod + ".py"
            shutil.copyfile(Path(__file__).with_name(name), package / name)
        for name in ("G.json.gz", "scenarios.json"):
            shutil.copyfile(folder / name, root / name)
        code = "import sys;sys.path.insert(0,'.');from runtime.isolated import main;main()"
        subprocess.run([sys.executable, "-I", "-S", "-B", "-c", code], cwd=root, check=True)
        for name in OUTPUTS:
            if verify:
                from gzip import decompress
                original, actual = (folder / name).read_bytes(), (root / name).read_bytes()
                if name.endswith(".gz"):
                    original, actual = decompress(original), decompress(actual)
                check(original == actual, ("different isolated result", name))
            else:
                shutil.copyfile(root / name, folder / name)
