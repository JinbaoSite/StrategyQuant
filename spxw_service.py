"""Generate and verify the SPXW service unit locally. This file does not install it."""
import os
import pwd
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
UNIT = ROOT / ".live" / "strategyquant-spxw.service"


def quote(value):
    """Escape systemd specifiers and double-quoted unit string literals."""
    value = str(value)
    if any(x in value for x in ('\n', '\r', '\0')):
        raise ValueError("Invalid service path")
    return '"' + value.replace('\\','\\\\').replace('"','\\"').replace('%','%%') + '"'


def unit(root, python, account):
    # Run under the same account as the local simulator and its Git config.
    # Other filesystems are read-only. Git needs a writable private temp directory.
    return f"""[Unit]
Description=StrategyQuant SPXW V6 continuous paper simulator
After=network-online.target
Wants=network-online.target
StartLimitIntervalSec=0

[Service]
Type=notify
NotifyAccess=main
User={account.pw_name}
WorkingDirectory={str(root).replace('%', '%%')}
Environment={quote('HOME=' + account.pw_dir)}
Environment=TZ=Asia/Shanghai
Environment=GIT_TERMINAL_PROMPT=0
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart={quote(python)} -u spxw_live.py --publish
Restart=always
RestartSec=15s
RestartPreventExitStatus=75
WatchdogSec=180s
TimeoutStartSec=120s
TimeoutStopSec=30s
KillMode=control-group
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ReadWritePaths={quote(root)}

[Install]
WantedBy=multi-user.target
"""


def main():
    UNIT.parent.mkdir(mode=0o700, exist_ok=True)
    content = unit(ROOT, sys.executable, pwd.getpwuid(os.getuid()))
    draft = UNIT.with_suffix('.tmp')
    draft.write_text(content)
    draft.replace(UNIT)
    subprocess.run(['systemd-analyze','verify','--man=no',str(UNIT)], check=True)
    print(UNIT)


if __name__ == "__main__":
    main()
