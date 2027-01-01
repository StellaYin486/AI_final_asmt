"""Checks that use no camera, system input, Steam or game installation."""
import os
from pathlib import Path
import socket
import subprocess
import unittest
import tempfile
import shutil
import sys
from tests.run_watch import check_listener

ROOT=Path(__file__).resolve().parents[1]


class ReleaseTests(unittest.TestCase):
    def test_immediate_reopen_and_no_second_listener(self):
        host="127.0.0.1"
        with socket.create_server((host,0)) as server:
            port=server.getsockname()[1]
            with self.assertRaisesRegex(RuntimeError,str(port)):
                check_listener(host,port)
            with socket.create_connection((host,port),timeout=2) as client:
                channel,_=server.accept()
                with channel:channel.shutdown(socket.SHUT_WR)
                self.assertEqual(client.recv(1),b"")
        for _ in range(3):
            check_listener(host,port)

    @unittest.skipUnless(sys.platform=="darwin", "macOS launchers")
    def test_launch_modes_with_stub_engine(self):
        with tempfile.TemporaryDirectory() as tmp:
            f=Path(tmp)
            for src in ROOT.glob("*.command"):shutil.copy2(src,f/src.name)
            (f/"tools").mkdir()
            (f/".venv/bin").mkdir(parents=True)
            (f/"手势分类实验台.html").write_text("offline")
            def stub(path,content):
                p=f/path
                p.write_text("#!/bin/bash\n"+content+"\n")
                p.chmod(0o700)
            stub(".venv/bin/python","echo check")
            stub("tools/focus",'echo "MODE $* $FOCUS_CONTINUOUS-$FOCUS_DUEL-$FOCUS_COURSE-$FOCUS_ONSET"')
            env=dict(os.environ,FOCUS_DUEL="wrong",FOCUS_CONTINUOUS="dirty",FOCUS_COURSE="film")
            def call(name,*args):
                return subprocess.run(["/bin/bash",str(f/(name+".command")),*args],env=env,
                                      cwd=tmp,check=True,text=True,capture_output=True).stdout
            for name in ("自动结印","实时手势练习场"):
                self.assertIn("MODE gesture-range 1---svm",call(name))
            self.assertIn("MODE gesture-range 1-standard--svm",call("宿傩挑战"))
            self.assertIn("MODE gesture-range ---svm",call("按键版练习场"))
            self.assertIn("MODE gesture-range --guide-svm",call("课程联测"))
            self.assertNotIn("MODE ",call("课程拍摄","--check"))
            with self.assertRaises(subprocess.CalledProcessError):call("自动结印","bad-option")
