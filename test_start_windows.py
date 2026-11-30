"""Exercise the actual batch launcher without running an installer or using the network."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest


@unittest.skipUnless(os.name == "nt", "Windows launcher")
class LauncherTest(unittest.TestCase):
    def test_python_consent_and_discovery(self):
        windows = Path(os.environ["SystemRoot"])
        csc = windows / "Microsoft.NET/Framework/v4.0.30319/csc.exe"
        if not csc.exists():
            self.skipTest("C# compiler for disposable executable stubs unavailable")
        with tempfile.TemporaryDirectory(prefix="X3P launcher ") as tmp:
            root = Path(tmp)
            shutil.copyfile(Path(__file__).with_name("start.bat"), root/"start.bat")
            (root/"x3p_gui.py").touch()
            source = root/"Stub.cs"
            source.write_text(r'''
using System;
using System.IO;
using System.Reflection;
class Stub {
    static int Main(string[] args) {
        string exe = Assembly.GetExecutingAssembly().Location;
        string name = Path.GetFileName(exe);
        string cmd = String.Join(" ", args);
        File.AppendAllText("calls", name + " " + cmd + Environment.NewLine);
        if (name == "winget.exe") {
            if (Environment.GetEnvironmentVariable("FAIL_INSTALL") == "1") return 1;
            string dir = @"local\Programs\Python\Python313";
            Directory.CreateDirectory(dir);
            File.Copy(exe, Path.Combine(dir, "python.exe"));
            return 0;
        }
        if (name == "python.exe" && exe.Contains("Python313")) {
            if (cmd == "-m venv .venv") return 1; // stop after confirming rediscovery
            return 0;
        }
        return 1; // placeholder, not a usable interpreter
    }
}
''', encoding="ascii")
            subprocess.run([str(csc), "/nologo", "/out:py.exe", "Stub.cs"], cwd=root, check=True)
            for name in ("python.exe", "winget.exe"):
                shutil.copyfile(root/"py.exe", root/name)
            # PATH deliberately excludes all real Python and WinGet installations.
            env = dict(os.environ, PATH=str(windows/"System32"), LOCALAPPDATA=str(root/"local"))
            def launch(answer, fail=False):
                (root/"calls").write_text("")
                subprocess.run([os.environ["ComSpec"], "/d", "/c", "start.bat"], cwd=root,
                               env=dict(env, FAIL_INSTALL=str(int(fail))), input=answer,
                               capture_output=True, timeout=15)
                return (root/"calls").read_text()

            self.assertNotIn("winget.exe", launch(b"N"))
            self.assertNotIn("-m venv", launch(b"J", fail=True))
            calls = launch(b"J")
            self.assertEqual(calls.count("winget.exe install"), 1)
            self.assertIn("--exact --id Python.Python.3.13", calls)
            self.assertIn("python.exe -m venv .venv", calls)
            self.assertNotIn("winget.exe", launch(b""))
