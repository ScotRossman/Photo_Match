import tempfile
import unittest
from pathlib import Path
from PIL import Image

from photomatch.scanner import (
    find_duplicate_images,
    find_duplicate_photos,
)


class FindDuplicatePhotosTests(unittest.TestCase):
    def test_finds_exact_duplicates_recursively_and_ignores_non_photos(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            nested = root / "nested"
            nested.mkdir()
            first = root / "first.JPG"
            second = nested / "copy.jpg"
            first.write_bytes(b"same photo bytes")
            second.write_bytes(b"same photo bytes")
            (root / "notes.txt").write_bytes(b"same photo bytes")

            groups = find_duplicate_photos(root)

            self.assertEqual(groups, [[first, second]])

    def test_does_not_group_different_content_or_single_files(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            (root / "one.png").write_bytes(b"first")
            (root / "two.png").write_bytes(b"second")
            (root / "readme.txt").write_bytes(b"ignored")

            self.assertEqual(find_duplicate_photos(root), [])

    def test_rejects_missing_or_non_directory_path(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            file_path = root / "photo.jpg"
            file_path.write_bytes(b"photo")

            with self.assertRaises(NotADirectoryError):
                find_duplicate_photos(root / "missing")
            with self.assertRaises(NotADirectoryError):
                find_duplicate_photos(file_path)

    def test_groups_exact_duplicates_before_resized_matches(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            first = root / "first.jpg"
            copy = root / "copy.jpg"
            resized = root / "resized.jpg"

            original = Image.new("RGB", (64, 64), "white")
            original.save(first)
            original.save(copy)
            original.resize((32, 32)).save(resized)

            groups = find_duplicate_images(root, dhash_threshold=4)

            self.assertEqual(len(groups), 1)
            self.assertEqual(
                set(groups[0]["files"]),
                {first, copy, resized},
            )
            self.assertEqual(groups[0]["match_type"], "perceptual")

    def test_zero_byte_image_reports_decode_error_without_callback_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            invalid = root / "empty.jpg"
            invalid.write_bytes(b"")
            decode_errors: list[tuple[Path, OSError]] = []

            groups = find_duplicate_images(
                root,
                on_decode_error=lambda path, error: decode_errors.append((path, error)),
            )

            self.assertEqual(groups, [])
            self.assertEqual([path for path, _ in decode_errors], [invalid])


if __name__ == "__main__":
    unittest.main()
