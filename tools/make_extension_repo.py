#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Monigotes Estudio 2.0 <info@monigotestudio.com>
"""Build the extension repository served from docs/extensions/ (index.json + zip).

Run after bumping the version in blender/anim2d_tools/blender_manifest.toml:
    python3 tools/make_extension_repo.py
Same as `blender --command extension server-generate`, without needing Blender.
Users add the repository URL once in Preferences > Get Extensions > Repositories; Blender then offers "Update".
"""
import hashlib
import json
import os
import subprocess
import sys
import tomllib

root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
src = os.path.join(root, "blender", "anim2d_tools")
out = os.path.join(root, "docs", "extensions")
with open(os.path.join(src, "blender_manifest.toml"), "rb") as f:
    m = tomllib.load(f)
os.makedirs(out, exist_ok=True)
for old in os.listdir(out):
    if old.endswith(".zip"):
        os.remove(os.path.join(out, old))
subprocess.check_call(["bash", os.path.join(root, "tools", "build_extension.sh")], stdout=subprocess.DEVNULL)
name = "%s-%s.zip" % (m["id"], m["version"])
zpath = os.path.join(out, name)
os.replace(os.path.join(root, "dist", "anim2d_tools-%s.zip" % m["version"]), zpath)
data = open(zpath, "rb").read()
entry = {k: m[k] for k in ("schema_version", "id", "name", "tagline", "version", "type", "maintainer",
                           "license", "blender_version_min", "tags") if k in m}
entry["website"] = "https://github.com/monigotestudio/anim2d-harmony-blender"
entry["archive_url"] = "./" + name
entry["archive_size"] = len(data)
entry["archive_hash"] = "sha256:" + hashlib.sha256(data).hexdigest()
with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as f:
    json.dump({"version": "v1", "blocklist": [], "data": [entry]}, f, indent=2)
    f.write("\n")
print("OK", name, entry["archive_size"], "bytes")
