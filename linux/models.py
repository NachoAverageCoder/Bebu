from pathlib import Path
import subprocess
import sys

choices = {
    "auto": "Auto  ·  Prefer Large v3",
    "large-v3": "Large v3  ·  Translation quality",
    "medium": "Medium  ·  Balanced",
    "small": "Small  ·  Fast captions",
}
names = {"large-v3":"Large v3", "medium":"Medium", "small":"Small"}
settings = Path("model.txt")

def initial():
    if "--fast" in sys.argv:
        return "small"
    if "--model" in sys.argv:
        return sys.argv[sys.argv.index("--model")+1]
    value = settings.read_text().strip() if settings.exists() else "auto"
    return value if value in choices else "auto"

def candidates(choice):
    if choice != "auto":
        return [choice]
    try:
        free = int(subprocess.check_output(
            ["nvidia-smi","--query-gpu=memory.free","--format=csv,noheader,nounits"],
            text=True, timeout=3).splitlines()[0])
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        free = 8192
    return [key for key, minimum in (("large-v3",4500),("medium",2200),("small",0))
            if free >= minimum]
