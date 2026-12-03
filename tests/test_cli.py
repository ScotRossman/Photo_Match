import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from photomatch.cli import main

TEST_DATA = Path(__file__).parent / "testData"


class CommandLineTests(unittest.TestCase):
    def test_real_photo_collection_json_report_contains_duplicate_groups(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            report_path = Path(temporary_directory) / "report.json"

            with patch("sys.stdout"):
                result = main([str(TEST_DATA), "--json", str(report_path)])

            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(result, 0)
            self.assertEqual(report["method"], "exact_sha256")
            self.assertEqual(report["root"], str(TEST_DATA.resolve()))
            self.assertEqual(
                report["duplicate_groups"],
                [
                    {"files": ["IMG_0063 copy.HEIC", "IMG_0063.HEIC"]},
                    {"files": ["IMG_5267 copy.JPG", "IMG_5267.JPG"]},
                    {"files": ["IMG_5268 copy.JPG", "IMG_5268.JPG"]},
                    {"files": ["IMG_5269 copy.JPG", "IMG_5269.JPG"]},
                ],
            )

    def test_json_report_contains_duplicate_group(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "one.jpg").write_bytes(b"identical")
            (root / "two.jpg").write_bytes(b"identical")
            report_path = root / "report.json"

            with patch("sys.stdout"):
                result = main([str(root), "--json", str(report_path)])

            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(result, 0)
            self.assertEqual(report["method"], "exact_sha256")
            self.assertEqual(
                report["duplicate_groups"][0]["files"],
                ["one.jpg", "two.jpg"],
            )

    def test_read_error_is_reported_with_nonzero_exit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "one.jpg").write_bytes(b"photo")

            with (
                patch("photomatch.scanner._sha256", side_effect=PermissionError("denied")),
                patch("sys.stderr") as stderr,
                patch("sys.stdout"),
            ):
                result = main([str(root)])

            self.assertEqual(result, 1)
            self.assertIn("Error reading", "".join(call.args[0] for call in stderr.write.call_args_list))

    def test_distance_option_writes_perceptual_report_and_continues(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            from PIL import Image

            original = root / "original.jpg"
            resized = root / "resized.jpg"
            (root / "empty.jpg").write_bytes(b"")
            image = Image.new("RGB", (64, 64), "blue")
            image.save(original)
            image.resize((32, 32)).save(resized)
            report_path = root / "report.json"

            with patch("sys.stdout"), patch("sys.stderr"):
                result = main([str(root), "--distance", "4", "--json", str(report_path)])

            report = json.loads(report_path.read_text(encoding="utf-8"))
            self.assertEqual(result, 0)
            self.assertEqual(report["method"], "exact_sha256_and_dhash")
            self.assertEqual(report["duplicate_groups"][0]["match_type"], "perceptual")


if __name__ == "__main__":
    unittest.main()
