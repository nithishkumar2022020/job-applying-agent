import os
import plistlib
import subprocess
import sys
from pathlib import Path

LABEL = 'dev.roleatlas.discovery'


def service_definition(base, port):
    logs = Path(base) / 'data/service-logs'
    return dict(Label=LABEL, ProgramArguments=[str(Path(sys.executable).absolute()), str(Path(base) / 'main.py'), 'service', 'run', '--port', str(port)],
                WorkingDirectory=str(base), RunAtLoad=True, KeepAlive=True, ThrottleInterval=30,
                EnvironmentVariables=dict(ROLEATLAS_BACKGROUND='1', PYTHONUNBUFFERED='1'),
                StandardOutPath=str(logs / 'stdout.log'), StandardErrorPath=str(logs / 'stderr.log'))


def manage_service(action, base, port=8011):
    if sys.platform != 'darwin':
        raise RuntimeError('The login service installer requires macOS; use service run for foreground testing.')
    domain = f'gui/{os.getuid()}'
    path = Path.home() / 'Library/LaunchAgents' / (LABEL + '.plist')
    target = domain + '/' + LABEL
    if action == 'install':
        path.parent.mkdir(parents=True, exist_ok=True)
        (Path(base) / 'data/service-logs').mkdir(parents=True, exist_ok=True)
        if path.exists():
            subprocess.run(['/bin/launchctl', 'bootout', target], capture_output=True)
        path.write_bytes(plistlib.dumps(service_definition(base, port)))
        path.chmod(0o600)
        subprocess.run(['/bin/launchctl', 'bootstrap', domain, str(path)], check=True)
        return dict(installed=True, port=port, message='Starts at login. Open the local dashboard to enable browser notifications.')
    if action == 'uninstall':
        subprocess.run(['/bin/launchctl', 'bootout', target], capture_output=True)
        path.unlink(missing_ok=True)
        return dict(installed=False, data_preserved=True)
    if action == 'stop':
        result = subprocess.run(['/bin/launchctl', 'bootout', target], capture_output=True, text=True)
    elif action == 'start':
        result = subprocess.run(['/bin/launchctl', 'bootstrap', domain, str(path)], capture_output=True, text=True)
    elif action == 'restart':
        result = subprocess.run(['/bin/launchctl', 'kickstart', '-k', target], capture_output=True, text=True)
    else:
        result = subprocess.run(['/bin/launchctl', 'print', target], capture_output=True, text=True)
    probe = result if action == 'status' else subprocess.run(['/bin/launchctl', 'print', target], capture_output=True, text=True)
    return dict(installed=path.exists(), loaded=probe.returncode == 0, success=result.returncode == 0,
                details=(result.stdout or result.stderr)[-2500:])
