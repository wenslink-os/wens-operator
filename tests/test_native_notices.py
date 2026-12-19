import hashlib
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parent.parent
with patch.object(sys, "path", [str(ROOT/"scripts"), *sys.path]):
    spec = importlib.util.spec_from_file_location("collector", ROOT/"scripts"/"collect-notices.py")
    collector = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(collector)
    import native_notices as native


def sha(data):
    return hashlib.sha256(data).hexdigest()


class NativeNoticesTests(unittest.TestCase):
    def test_code_and_cache_excluded(self):
        for name in ("packaging/licenses/__init__.py", "pip/licenses/__pycache__/x.pyc",
                     "pkg.dist-info/licenses/COPYING.py", "pkg.dist-info/licenses/LICENSE.dll"):
            self.assertFalse(collector.is_notice_member(Path(name)), name)
        for name in ("pkg.dist-info/licenses/LICENSE.APACHE", "pkg.dist-info/licenses/nested/COPYRIGHT",
                     "pkg.dist-info/licenses/README.txt", "license.terms"):
            self.assertTrue(collector.is_notice_member(Path(name)), name)
        self.assertFalse(collector.is_notice_member(Path("packaging/licenses/_spdx.txt")))

    def test_copy_only_text_inside_root(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)/"root"; root.mkdir()
            out = Path(d)/"out"
            license_file = root/"LICENSE"; license_file.write_bytes(b"Copyright 2026\r\nPermission granted.\n")
            entry = collector.store_notice(license_file, root, out)
            self.assertEqual(entry["sha256"],sha(license_file.read_bytes()))
            self.assertEqual((out/entry["name"]).read_bytes(),license_file.read_bytes())
            self.assertEqual(entry["source_path"],"LICENSE")
            license_file.write_bytes(b"MZ\x00\x00")
            self.assertIsNone(collector.store_notice(license_file, root, out))
            outer = Path(d)/"LICENSE"; outer.write_text("not inside root")
            self.assertIsNone(collector.store_notice(outer, root, out))

    def test_version_bound_upstream_licenses(self):
        with tempfile.TemporaryDirectory() as d:
            found = collector.upstream_notices(Path(d),{"cpython":"3.12.10","openssl":"OpenSSL 3.0.16 11 Feb 2025"})
            self.assertEqual(len(found),7)
            for entry in found:
                self.assertEqual(sha((Path(d)/"upstream"/entry["name"]).read_bytes()),entry["sha256"])
        with tempfile.TemporaryDirectory() as d:
            self.assertEqual(collector.upstream_notices(Path(d),{"cpython":"3.13.0","openssl":"OpenSSL 3.5.0"}),[])

    def test_upstream_hash_tampering_refused(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)/"docs"/"native-licenses"; root.mkdir(parents=True)
            (root/"LICENSE").write_text("different")
            (root/"sources.json").write_text(json.dumps([{"name":"LICENSE","sha256":"0"*64,"component":"CPython","version":"3.12.10"}]))
            with patch.object(collector,"ROOT",Path(d)), self.assertRaisesRegex(ValueError,"integrity"):
                collector.upstream_notices(Path(d),{"cpython":"3.12.10"})

    def test_exact_source_hash_not_filename_alone(self):
        with tempfile.TemporaryDirectory() as d:
            site = Path(d)/"site"; site.mkdir()
            base = Path(d)/"base"; base.mkdir()
            path = site/"native.pyd"; path.write_bytes(b"payload")
            dist=SimpleNamespace(files=[Path("native.pyd")],metadata={"Name":"Example"},version="1.0",
                                 locate_file=lambda member: site/member)
            ix=native.source_index(["native.pyd"],[dist],site,base)
            same=native.map_native("_internal/native.pyd",sha(b"payload"),ix,{})
            changed=native.map_native("_internal/native.pyd",sha(b"different"),ix,{})
            self.assertEqual(same["source_matches"][0]["component"],"Example")
            self.assertEqual(same["status"],"source_matched")
            self.assertEqual(changed["source_matches"],[])
            self.assertEqual(changed["status"],"source_unresolved")

    def test_microsoft_rights_not_inferred(self):
        value={"component":"Microsoft Windows runtime","sha256":sha(b"test"),"version":"1"}
        result=native.map_native("_internal/VCRUNTIME140.dll",sha(b"test"),{"vcruntime140.dll":[value]}, {})
        self.assertEqual(result["source_matches"],[value])
        self.assertEqual(result["status"],"microsoft_redistribution_unverified")
        self.assertTrue(result["manual_review_required"])
        self.assertEqual(native.native_summary([result])["redistribution_clearance"],"not_established")

    def test_native_hints_are_not_hash_proofs(self):
        result=native.map_native("_internal/libssl-3.dll",sha(b"test"),{},{"openssl":"OpenSSL 3.0.16"})
        self.assertEqual(result["component_hint"],"OpenSSL")
        self.assertEqual(result["source_matches"],[])
        self.assertEqual(result["status"],"runtime_license_review_required")
        result=native.map_native("_internal/_lzma.pyd",sha(b"test"),{},{"cpython":"3.13.0"})
        self.assertIsNone(result["version_hint"])

    def test_pe_parse_failure_is_safe(self):
        self.assertEqual(native.pe_metadata(b"invalid executable"), {})


class InstallerEvidenceTests(unittest.TestCase):
    def fixture(self,d, native_bytes=b"app", notice_bytes=b"notice", payload_native=b"app",payload_notice=b"notice"):
        root=Path(d)
        out=root/"ThirdPartyNotices"; out.mkdir()
        inventory={"frozen_native_files":[{"path":"WENS-Operator.exe","sha256":sha(native_bytes)}],
                   "runtime_versions":{"cpython":"3.12.10"}}
        inventory_data=json.dumps(inventory).encode()
        (out/"inventory.json").write_bytes(inventory_data)
        (out/"LICENSE").write_bytes(notice_bytes)
        archive=root/"THIRD-PARTY-NOTICES.zip"
        with zipfile.ZipFile(archive,"w") as z:
            z.writestr("inventory.json",inventory_data);z.writestr("LICENSE",notice_bytes)
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("ThirdPartyNotices/inventory.json",inventory_data)
            z.writestr("ThirdPartyNotices/LICENSE",payload_notice)
            z.writestr("WENS-Operator.exe",payload_native)
        items={"payload.zip":buf.getvalue(),"VCRUNTIME140.dll":b"runtime"}
        reader=SimpleNamespace(toc={name:(0,len(data),len(data),0,"b") for name,data in items.items()},
                               extract=lambda name: items[name])
        installer=root/"WENS-Operator-Setup-v1.1.7.exe"; installer.write_bytes(b"fixture-installer")
        return installer,archive,out,reader

    def run_fixture(self,fixture):
        installer,archive,out,reader=fixture
        with patch.object(collector,"source_index",return_value={}):
            collector.append_installer_inventory(installer,archive,out,reader_factory=lambda _: reader)

    def test_installer_packet_and_app_hashes(self):
        with tempfile.TemporaryDirectory() as d:
            fixture=self.fixture(d)
            self.run_fixture(fixture)
            with zipfile.ZipFile(fixture[1]) as z:
                report=json.loads(z.read("installer-native-inventory.json"))
            self.assertEqual(report["embedded_app_native_hashes_verified"],1)
            self.assertEqual(report["embedded_app_notice_hashes_verified"],2)
            self.assertEqual(report["installer_archive_native_files"][0]["status"],"microsoft_redistribution_unverified")
            self.assertEqual(report["installer"]["sha256"],sha(b"fixture-installer"))
            self.assertNotIn("installer-native-inventory.json",[p.name for p in fixture[2].iterdir()])

    def test_tampered_payload_is_refused(self):
        for keyword in ({"payload_native":b"tampered"},{"payload_notice":b"tampered"}):
            with tempfile.TemporaryDirectory() as d:
                fixture=self.fixture(d,**keyword)
                with self.assertRaisesRegex(ValueError,"hash mismatch"):
                    self.run_fixture(fixture)
                with zipfile.ZipFile(fixture[1]) as z:
                    self.assertNotIn("installer-native-inventory.json",z.namelist())

    def test_missing_payload_is_refused(self):
        with tempfile.TemporaryDirectory() as d:
            fixture=self.fixture(d)
            del fixture[3].toc["payload.zip"]
            with self.assertRaisesRegex(ValueError,"exactly one"):
                self.run_fixture(fixture)

    def test_real_pyinstaller_carchive_reader(self):
        try:
            from PyInstaller.archive.writers import CArchiveWriter
        except ImportError:
            self.skipTest("Optional PyInstaller archive integration")
        with tempfile.TemporaryDirectory() as d:
            installer, archive, out, reader = self.fixture(d)
            entries = []
            for name in reader.toc:
                source = Path(d) / name
                source.write_bytes(reader.extract(name))
                entries.append((name, str(source), True, "x"))
            CArchiveWriter(str(installer), entries, "python312.dll")
            with patch.object(collector, "source_index", return_value={}):
                collector.append_installer_inventory(installer, archive, out)
            with zipfile.ZipFile(archive) as z:
                report = json.loads(z.read("installer-native-inventory.json"))
            self.assertEqual(report["embedded_app_native_hashes_verified"], 1)
            self.assertEqual(report["installer_archive_native_files"][0]["sha256"], sha(b"runtime"))
