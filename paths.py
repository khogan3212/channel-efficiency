"""Where things live. CHANNEL_EFF_HOME moves every generated file (the tests use it to run in a temp folder);
CHANNEL_EFF_SOURCE points sources.py at another folder of source files."""
import json
import os

CODE = os.path.dirname(os.path.abspath(__file__))
HOME = os.environ.get("CHANNEL_EFF_HOME") or CODE
SOURCE = os.environ.get("CHANNEL_EFF_SOURCE") or os.path.join(CODE, "sample_data")

BUILD = os.path.join(HOME, "build")                 # rebuilt on every run
FROZEN = os.path.join(HOME, "frozen_snapshot")      # written once by freeze_history.py, never touched again
LOCKED = os.path.join(HOME, "locked")               # one spend and one member snapshot per locked quarter
TEMPLATE = os.path.join(CODE, "channel-efficiency-dashboard.template.html")
DASHBOARD = os.path.join(HOME, "channel-efficiency-dashboard.html")


def jload(path, default=None):
    if not os.path.exists(path):
        if default is None:
            raise FileNotFoundError(path)
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def jdump(obj, path, indent=None):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, indent=indent, ensure_ascii=False)


def build(name):
    return os.path.join(BUILD, name)
