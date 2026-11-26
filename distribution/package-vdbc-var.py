#!/usr/bin/env python3
"""Build the VDBC source package as a ZIP-based V++ Archive."""

import hashlib
import json
from pathlib import Path
import re
import zipfile


root = Path(__file__).resolve().parent.parent
version = (root / "VERSION").read_text().strip()
revision = (root / "distribution/VPP_REVISION").read_text().strip()
if not re.fullmatch(r"(0|[1-9][0-9]{0,8})(\.(0|[1-9][0-9]{0,8})){2}", version):
    raise ValueError("Invalid VDBC version")
if not re.fullmatch(r"[0-9a-f]{40}", revision):
    raise ValueError("Invalid V++ revision")

name = f"vdbc-{version}"
dist = root / "dist"
dist.mkdir(exist_ok=True)
archive = dist / f"{name}.var"
manifest = {"schema": 1, "name": "vdbc", "version": version, "dependencies": []}
example = (root / "examples/vdbc_application.vi").read_text(encoding="utf-8")
example = example.replace("..driver.vdbc.", "..chính.")
readme = (root / "distribution/VDBC_README.md").read_text(encoding="utf-8")
start = readme.index("Cần VDK/V++")
end = readme.index("Kết nối tới VDB Server", start)
readme = readme[:start] + f"""Cần VDK/V++ tương thích với `VPP_REVISION`. VAR là gói ZIP chứa
mã nguồn V++ và manifest `vpp.json`. CLI hiện cần giải nén trước khi sử dụng.

```sh
shasum -a 256 -c {name}.var.sha256
unzip {name}.var
cd {name}
vpp build examples/vdbc_application.vi -o vdbc-application
```

Trong một project V++ có `vpp.json`, cài thư mục đã giải nén:

```sh
vpp gói cài đặt /path/to/{name} vdbc
```

Import API chính bằng `nhập vdbc.Kết Nối VDBC;`.

""" + readme[end:]
readme = readme.replace("`..driver.vdbc.Kết Nối VDBC`", "`..chính.Kết Nối VDBC`")

entries = {
    "vpp.json": (json.dumps(manifest, indent=2) + "\n").encode(),
    "chính.vi": (root / "driver/vdbc.vi").read_bytes(),
    "VERSION": (root / "VERSION").read_bytes(),
    "VPP_REVISION": (root / "distribution/VPP_REVISION").read_bytes(),
    "README.md": readme.encode(),
    "PROTOCOL.md": (root / "server/PROTOCOL.md").read_bytes(),
    "examples/vdbc_application.vi": example.encode(),
}
for module in ("vdb_client", "vdbc_exception", "vdbc_metadata", "vdbc_result"):
    entries[f"{module}.vi"] = (root / f"driver/{module}.vi").read_bytes()

with zipfile.ZipFile(archive, "w") as package:
    for path, data in sorted(entries.items()):
        info = zipfile.ZipInfo(f"{name}/{path}")
        info.create_system = 3
        info.external_attr = 0o100644 << 16
        package.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)

digest = hashlib.sha256(archive.read_bytes()).hexdigest()
archive.with_suffix(".var.sha256").write_text(f"{digest}  {archive.name}\n")
print(f"VDBC VAR: {archive}")
