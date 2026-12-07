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

    # ---- macOS without Command Line Tools: /usr/bin/python3 is a stub that opens an install dialog.
    # Untested on a real Mac: these use stub `uname` and `xcode-select` and the host's /usr/bin/python3.

    def mac_setup(self, xcode_ok):
        write_exe(os.path.join(self.bin, "uname"), "#!/bin/sh\necho Darwin\n")
        write_exe(os.path.join(self.bin, "xcode-select"), "#!/bin/sh\nexit %d\n" % (0 if xcode_ok else 2))
        # a marker proves which interpreter ran
        write_exe(os.path.join(self.bin, "python"), '#!/bin/sh\necho used-python-fallback >&2\nexec "%s" "$@"\n' % sys.executable)

    def run_with_system_path(self):
        env = {"PATH": self.bin + ":/usr/bin", "PINGVOICE_CONFIG_DIR": os.path.join(self.tmp, "cfg"), "HOME": self.tmp}
        return subprocess.run(["/bin/sh", RUN, "--agent", "generic", "status"],
                              capture_output=True, text=True, env=env, cwd=self.tmp)

    @unittest.skipUnless(os.path.exists("/usr/bin/python3"), "needs /usr/bin/python3")
    def test_skips_the_system_python3_stub_on_a_mac_without_command_line_tools(self):
        self.mac_setup(xcode_ok=False)
        proc = self.run_with_system_path()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("used-python-fallback", proc.stderr)

    @unittest.skipUnless(os.path.exists("/usr/bin/python3"), "needs /usr/bin/python3")
    def test_uses_the_system_python3_when_command_line_tools_are_installed_or_not_a_mac(self):
        self.mac_setup(xcode_ok=True)
        proc = self.run_with_system_path()
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertNotIn("used-python-fallback", proc.stderr)
        write_exe(os.path.join(self.bin, "uname"), "#!/bin/sh\necho Linux\n")
        write_exe(os.path.join(self.bin, "xcode-select"), "#!/bin/sh\nexit 2\n")
        proc = self.run_with_system_path()
        self.assertNotIn("used-python-fallback", proc.stderr)

    def test_reports_when_nothing_works(self):
        proc = self.run_launcher()
        self.assertEqual(proc.returncode, 127)
        self.assertIn("needs Python 3.8+", proc.stderr)


if __name__ == "__main__":
    unittest.main()
