"""Offline checks of the unified runner and two-file publication."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

import live
import spxw_live as spx


class JoinedTests(unittest.TestCase):
    def test_stale_or_divergent_options_not_published(self):
        stored = {'updatedAt':5,'days':[{'date':'2026-12-18','status':'closed','pnl':146}]}
        with patch.object(live, 'git', return_value=spx.encode(stored)) as git:
            live.stage_options('idx','head',stored)
            bad = dict(updatedAt=6,days=[])
            with self.assertRaises(ValueError):
                live.stage_options('idx','head',bad)
            self.assertTrue(all(c.args[0]=='show' for c in git.call_args_list))

    def test_gate_failure_still_allows_spxw_snapshot(self):
        options = live.OptionsWorker()
        options.latest = {"heartbeat":3600}
        pub = live.Publisher(options)
        with patch.object(spx, "publish") as send:
            pub.background(None,None)
            pub.background(None,None)
            send.assert_called_once_with(options.latest)

    def test_unified_handoff_and_publication(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)/'work'
            root.mkdir()
            origin=Path(temp)/'origin.git'
            def command(*args):
                return subprocess.check_output(args,cwd=root,text=True,stderr=subprocess.STDOUT,timeout=25).strip()
            def git(*args):
                return command('git',*args)
            git('init','--bare','-q',str(origin))
            git('init','-qb','main')
            git('config','user.name','Test')
            git('config','user.email','test@example.org')
            git('remote','add','origin',str(origin))
            (root/'docs').mkdir()
            (root/'seed').mkdir()
            (root/'seed/us-sessions.json').write_text('{}')
            (root/live.FILE).write_text('window.simulation={"end":0};\n')
            (root/spx.FILE).write_text(spx.encode({'days':[{'date':'2026-12-18','status':'flat'}],'updatedAt':1}))
            git('add','docs')
            git('commit','-qm','Initial paper state')
            git('push','-q','origin','main')
            for file in ['run.sh','spxw.sh','spxw.py','spxw_live.py']:
                shutil.copy2(live.ROOT/file,root/file)
            (root/'engine.py').write_text('STEP=60\n')
            (root/'build_site.py').write_text("""
import time
NAMES={'first':'A','second':'B'}
def load_reports(mode):return {}
def simulate(reports,end):
    time.sleep(.3)
    return dict(end=end,items={k:dict(series=[1000],trades=[],qty=0,position=None) for k in NAMES})
""")
            # Emulate the old process in this temporary directory only.
            (root/'live.py').write_text("""
import fcntl,os,time
with open("live.lock","w") as f:
    fcntl.flock(f,fcntl.LOCK_EX)
    print(os.getpid(),file=f,flush=True)
    time.sleep(45)
""")
            old=subprocess.Popen([sys.executable,'live.py'],cwd=root)
            try:
                for _ in range(100):
                    if (root/'live.lock').exists() and (root/'live.lock').read_text().strip():break
                    time.sleep(.03)
                shutil.copy2(live.ROOT/'live.py',root/'live.py')
                self.assertIn('共用',command('./run.sh','upgrade'))
                old.wait(timeout=5)
                pid=int((root/'live.lock').read_text())
                self.assertNotEqual(pid,old.pid)
                self.assertEqual(pid,int((root/'.live/spxw.lock').read_text()))
                self.assertIn(str(pid),command('./run.sh','start'))
                for _ in range(100):
                    if git('rev-list','--count','origin/main')=='2':break
                    time.sleep(.06)
                self.assertEqual(set(git('diff','--name-only','origin/main^','origin/main').splitlines()),
                                 {live.FILE,spx.FILE})
                self.assertGreater(spx.decode(git('show','origin/main:'+spx.FILE))['heartbeat'],1)
                self.assertEqual(len(json.loads((root/'.live/simulation.json').read_text())['items']),2)
                self.assertIn(str(pid),command('./run.sh','status'))
            finally:
                if old.poll() is None:
                    old.terminate()
                    old.wait(timeout=5)
                command('./run.sh','stop')
