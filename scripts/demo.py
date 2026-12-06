"""Finite evaluation entry point used by Make and Docker."""

from pathlib import Path
import subprocess
import sys
from bondledger.engine import receipt, verify
from bondledger.schema import decode

subprocess.run(
    [sys.executable, "-m", "unittest", "discover", "-s", "tests"], check=True
)
for file in sorted(Path("examples").glob("case-*.json")):
    quote = receipt(decode(file.read_text()))
    print(
        f"{quote['input']['bond']['id']:8} clean {float(quote['result']['clean']):10.5f}  "
        f"payments {len(quote['result']['flows']):2}  replay {verify(quote)[:12]}"
    )
