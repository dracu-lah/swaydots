"""Every external command goes through here, with a timeout, so a hung tool never freezes the UI."""
import os
import shutil
import subprocess

MISSING = 127
TIMEOUT = 124


def have(tool):
    return shutil.which(tool) is not None


def run(argv, timeout=3.0, stdin_text=None):
    """Run argv, return (returncode, stdout, stderr). 127 when the tool is missing, 124 on timeout.
    stdin_text is fed on stdin (for secrets: never put a password in argv, `ps` shows it)."""
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, input=stdin_text,
                           stdin=None if stdin_text is not None else subprocess.DEVNULL)
    except FileNotFoundError:
        return MISSING, "", f"{argv[0]}: not found"
    except subprocess.TimeoutExpired:
        return TIMEOUT, "", f"{argv[0]}: timed out"
    except OSError as e:
        return MISSING, "", str(e)
    return p.returncode, p.stdout, p.stderr


def out(argv, timeout=3.0):
    """stdout when the command succeeded, else None."""
    rc, o, _ = run(argv, timeout)
    return o if rc == 0 else None


def spawn(argv, delay=0.0):
    """Start argv detached from the panel (it may close right after). Optional delay in seconds."""
    if delay:
        argv = ["sh", "-c", f"sleep {delay}; exec \"$@\"", "sh", *argv]
    try:
        subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except OSError:
        return False


def home(*parts):
    return os.path.join(os.path.expanduser("~"), *parts)
