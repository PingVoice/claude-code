import os
import shutil
import stat
import subprocess
import sys
import tempfile
import unittest

from helpers import HERE

RUN = os.path.join(HERE, "..", "pingvoice", "scripts", "run")


def write_exe(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, os.stat(path).st_mode | stat.S_IEXEC)


@unittest.skipIf(os.name == "nt", "POSIX launcher")
class LauncherTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.bin = os.path.join(self.tmp, "bin")
        os.mkdir(self.bin)
        # dirname is the only external tool the launcher needs
        os.symlink(shutil.which("dirname"), os.path.join(self.bin, "dirname"))

    def run_launcher(self):
        env = {"PATH": self.bin, "PINGVOICE_CONFIG_DIR": os.path.join(self.tmp, "cfg"), "HOME": self.tmp}
        return subprocess.run(["/bin/sh", RUN, "--agent", "generic", "status"],
                              capture_output=True, text=True, env=env, cwd=self.tmp)

    def test_skips_a_python3_that_does_not_work_and_uses_the_next_candidate(self):
        write_exe(os.path.join(self.bin, "python3"), "#!/bin/sh\necho stub >&2\nexit 1\n")
        write_exe(os.path.join(self.bin, "python"), '#!/bin/sh\nexec "%s" "$@"\n' % sys.executable)
        proc = self.run_launcher()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("signed_in: no", proc.stdout)

    def test_skips_a_python_older_than_3_8(self):
        write_exe(os.path.join(self.bin, "python3"), "#!/bin/sh\nexit 1\n")
        write_exe(os.path.join(self.bin, "python"), "#!/bin/sh\nexit 1\n")
        write_exe(os.path.join(self.bin, "uv"), '#!/bin/sh\nshift 2\nexec "%s" "$@"\n' % sys.executable)
        proc = self.run_launcher()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("signed_in: no", proc.stdout)

    def test_reports_when_nothing_works(self):
        proc = self.run_launcher()
        self.assertEqual(proc.returncode, 127)
        self.assertIn("needs Python 3.8+", proc.stderr)


if __name__ == "__main__":
    unittest.main()
