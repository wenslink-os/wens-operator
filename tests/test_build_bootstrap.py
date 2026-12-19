import importlib.util
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("wens_bootstrap", ROOT / "scripts" / "bootstrap-pip.py")
bootstrap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(bootstrap)


class BootstrapTests(unittest.TestCase):
    def test_pinned_wheel_and_same_interpreter(self):
        with patch.object(bootstrap.subprocess, "run", side_effect=[
            subprocess.CompletedProcess([], 0),
            subprocess.CompletedProcess([], 0, stdout="26.3.1\n"),
        ]) as run:
            bootstrap.bootstrap()
        install = run.call_args_list[0]
        args = install.args[0]
        self.assertEqual(args[:3], [bootstrap.sys.executable, "-m", "pip"])
        for flag in ("--isolated", "--upgrade", "--no-deps", "--only-binary=:all:",
                     "--require-hashes", "--index-url", "https://pypi.org/simple"):
            self.assertIn(flag, args)
        self.assertEqual(args[-1], str(ROOT / "requirements-build-bootstrap.txt"))
        self.assertTrue(install.kwargs["check"])
        self.assertEqual(run.call_args_list[1].args[0][0], bootstrap.sys.executable)
        self.assertTrue(run.call_args_list[1].kwargs["check"])

    def test_invalid_or_extra_requirements_abort_without_install(self):
        with tempfile.TemporaryDirectory() as tmp:
            file = Path(tmp) / "requirements.txt"
            for invalid in ("", "pip>=26.3.1", "pip==26.3.1 --hash=sha256:bad",
                            "pip==26.3.1 --hash=sha256:" + "a"*64 + "\nother==1.0.0"):
                file.write_text(invalid, encoding="utf-8")
                with patch.object(bootstrap, "REQUIREMENTS", file), patch.object(bootstrap.subprocess, "run") as run:
                    with self.assertRaises(ValueError):
                        bootstrap.bootstrap()
                    run.assert_not_called()

    def test_old_pip_after_upgrade_aborts(self):
        with patch.object(bootstrap.subprocess, "run", side_effect=[
            subprocess.CompletedProcess([], 0),
            subprocess.CompletedProcess([], 0, stdout="25.0.1\n"),
        ]):
            with self.assertRaisesRegex(ValueError, "Expected pip"):
                bootstrap.bootstrap()

    def test_install_error_stops_before_verification(self):
        with patch.object(bootstrap.subprocess, "run", side_effect=subprocess.CalledProcessError(1, "pip")) as run:
            with self.assertRaises(subprocess.CalledProcessError):
                bootstrap.bootstrap()
            run.assert_called_once()

    def test_build_bootstrap_precedes_dependency_install(self):
        source = (ROOT / "scripts" / "build-windows.ps1").read_text(encoding="utf-8")
        self.assertLess(source.index("scripts/bootstrap-pip.py"), source.index("-m pip install"))
        self.assertIn('throw "Build pip bootstrap failed."', source)

    def test_audit_bootstraps_only_scanner_and_preserves_full_scan(self):
        source = (ROOT / "scripts" / "audit-dependencies.ps1").read_text(encoding="utf-8")
        self.assertIn('& $audit (Join-Path $root "scripts\\bootstrap-pip.py")', source)
        self.assertNotIn("& $buildPython -m pip install", source)
        self.assertIn("-m pip freeze --all", source)
        self.assertIn("-m pip_audit --strict --path $site", source)
        self.assertNotIn("--ignore-vuln", source)
        self.assertIn('throw "Dependency audit failed or found known vulnerabilities.', source)

    def test_both_ci_and_release_require_resolved_audit_before_artifacts(self):
        ci = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        release = (ROOT / ".github" / "workflows" / "release.yml").read_text(encoding="utf-8")
        self.assertLess(ci.index("install-source-windows.ps1"), ci.index("audit-dependencies.ps1"))
        self.assertLess(ci.index("audit-dependencies.ps1"), ci.index("name: Preserve dependency evidence"))
        self.assertLess(release.index("install-source-windows.ps1"), release.index("audit-dependencies.ps1"))
        self.assertLess(release.index("audit-dependencies.ps1"), release.index("Create release checksums"))
        self.assertIn("needs: build", release)
        self.assertNotIn("build-windows.ps1", ci)
        self.assertNotIn("build-windows.ps1", release)
        self.assertIn("native_release_gate.py --archive", release)
        self.assertIn("if ($nativeExit -ne 0)", release)
        for content in (ci, release):
            self.assertIn("if: always()", content)
            self.assertIn("dist/python-build-sbom.json", content)
            self.assertNotIn("continue-on-error:", content)
