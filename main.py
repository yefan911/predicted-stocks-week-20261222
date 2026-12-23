#!/usr/bin/env python3
"""Sandbox entrypoint: copy PREDICTED.json to /output/PREDICTED.json."""
import os
import shutil

src = os.path.join(os.path.dirname(os.path.abspath(__file__)), "PREDICTED.json")
if not os.path.exists(src):
    src = "/bot/PREDICTED.json"
os.makedirs("/output", exist_ok=True)
shutil.copyfile(src, "/output/PREDICTED.json")
