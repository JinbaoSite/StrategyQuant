"""Exercise the service lifecycle without broker access or publishing."""
import fcntl
import os
from pathlib import Path
import pwd
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch

import spxw_live as worker
import spxw_service


class EndTest(BaseException):
    pass


class ServiceTests(unittest.TestCase):
    def test_watchdog_requires_successful_minute_and_single_instance(self):
        with tempfile.TemporaryDirectory() as folder, socket.socket(socket.AF_UNIX,socket.SOCK_DGRAM) as bus:
            state=Path(folder)
            addr=str(state/'notify')
            bus.bind(addr)
            bus.settimeout(.2)
            with patch.object(worker,'STATE',state), patch.dict(os.environ,NOTIFY_SOCKET=addr), \
                 patch.object(worker,'TimedRotatingFileHandler'), patch.object(worker.logging,'basicConfig'), \
                 patch.object(worker.logging,'exception') as errors, patch.object(worker.logging,'error'), \
                 patch.object(worker,'minute',side_effect=[ValueError('no ledger'),dict(market='pre',healthy=True),dict(market='pre',healthy=True)]), \
                 patch.object(worker.time,'sleep',side_effect=[None,None,EndTest]):
                with self.assertRaises(EndTest):
                    worker.loop(False)
                errors.assert_called_once()
                self.assertNotIn('NOTIFY_SOCKET',os.environ)
                first=bus.recv(1024).decode().splitlines()
                second=bus.recv(1024).decode().splitlines()
                self.assertIn('READY=1',first)
                self.assertNotIn('READY=1',second)
                for event in [first,second]:
                    self.assertIn('WATCHDOG=1',event)
                with self.assertRaises(socket.timeout):bus.recv(1024)
                with (state/'spxw.lock').open('a+') as lock:
                    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                    with self.assertRaises(SystemExit) as err:
                        worker.loop(False)
                    self.assertEqual(err.exception.code,75)

    def test_service_contract(self):
        unit=spxw_service.unit(Path('/tmp/test root'),sys.executable,pwd.getpwuid(os.getuid()))
        for setting in ['Type=notify','WatchdogSec=180s','Restart=always','RestartPreventExitStatus=75',
                        'WantedBy=multi-user.target','-u spxw_live.py --publish','NoNewPrivileges=true']:
            self.assertIn(setting,unit)
        self.assertNotIn('--once',unit)
        self.assertNotIn('OnCalendar=',unit)
