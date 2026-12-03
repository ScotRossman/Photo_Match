"""Find byte-identical image files beneath a directory."""

from __future__ import annotations

import hashlib
import os
from collections import defaultdict
from pathlib import Path
from typing import Callable

from PIL import Image

IMAGE_EXTENSIONS = frozenset(
    {
        ".3fr",
        ".arw",
        ".avif",
        ".bmp",
        ".cr2",
        ".cr3",
        ".dng",
        ".erf",
        ".gif",
        ".heic",
        ".heif",
        ".iiq",
        ".jpe",
        ".jpeg",
        ".jpg",
        ".kdc",
        ".mef",
        ".mos",
        ".mrw",
        ".nef",
        ".nrw",
        ".orf",
        ".pef",
        ".png",
        ".raf",
        ".rw2",
        ".srw",
        ".tif",
        ".tiff",
        ".webp",
    }
)
CHUNK_SIZE = 1024 * 1024
DEFAULT_DHASH_THRESHOLD = 4


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as photo:
        for chunk in iter(lambda: photo.read(CHUNK_SIZE), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _dhash(path: Path, hash_size: int = 8) -> int:
    """Return a difference hash for an image's visual structure."""
    if hash_size < 2:
        raise ValueError("hash_size must be at least 2")

    with Image.open(path) as image:
        image = image.convert("L")
        image = image.resize((hash_size + 1, hash_size), Image.Resampling.LANCZOS)
        pixels = list(image.getdata())

    result = 0
    width = hash_size + 1
    for row in range(hash_size):
        row_start = row * width
        for column in range(hash_size):
            left = pixels[row_start + column]
            right = pixels[row_start + column + 1]
            result = (result << 1) | int(left > right)
    return result


def _hamming_distance(first: int, second: int) -> int:
    return (first ^ second).bit_count()


def find_duplicate_photos(
    root: Path,
    on_error: Callable[[Path, OSError], None] | None = None,
) -> list[list[Path]]:
    """Return groups of photo paths with identical SHA-256 content."""
    root = root.resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")

    def report_walk_error(error: OSError) -> None:
        if on_error is not None:
            on_error(Path(error.filename or root), error)
        else:
            raise error

    by_digest: dict[str, list[Path]] = defaultdict(list)
    for current, _, filenames in os.walk(root, onerror=report_walk_error):
        directory = Path(current)
        for filename in filenames:
            path = directory / filename
            if path.suffix.casefold() not in IMAGE_EXTENSIONS:
                continue
            try:
                by_digest[_sha256(path)].append(path)
            except OSError as error:
                if on_error is not None:
                    on_error(path, error)
                else:
                    raise

    groups = [
        sorted(paths, key=lambda path: str(path).casefold())
        for paths in by_digest.values()
        if len(paths) > 1
    ]
    return sorted(groups, key=lambda group: str(group[0]).casefold())


def find_duplicate_images(
    root: Path,
    on_error: Callable[[Path, OSError], None] | None = None,
    on_decode_error: Callable[[Path, OSError], None] | None = None,
    dhash_threshold: int = DEFAULT_DHASH_THRESHOLD,
) -> list[dict[str, object]]:
    """Return exact and perceptual duplicate groups for supported images."""
    if dhash_threshold < 0:
        raise ValueError("dhash_threshold cannot be negative")

    root = root.resolve()
    if not root.is_dir():
        raise NotADirectoryError(f"Not a directory: {root}")

    def report_walk_error(error: OSError) -> None:
        if on_error is not None:
            on_error(Path(error.filename or root), error)
        else:
            raise error

    by_digest: dict[str, list[Path]] = defaultdict(list)
    eligible: list[Path] = []
    digest_by_path: dict[Path, str] = {}
    for current, _, filenames in os.walk(root, onerror=report_walk_error):
        directory = Path(current)
        for filename in filenames:
            path = directory / filename
            if path.suffix.casefold() not in IMAGE_EXTENSIONS:
                continue
            try:
                digest = _sha256(path)
                digest_by_path[path] = digest
                by_digest[digest].append(path)
                eligible.append(path)
            except OSError as error:
                if on_error is not None:
                    on_error(path, error)
                else:
                    raise

    parents = list(range(len(eligible)))

    def find(index: int) -> int:
        while parents[index] != index:
            parents[index] = parents[parents[index]]
            index = parents[index]
        return index

    def union(first: int, second: int) -> None:
        first_root = find(first)
        second_root = find(second)
        if first_root != second_root:
            parents[second_root] = first_root

    index_by_path = {path: index for index, path in enumerate(eligible)}
    perceptual_distances: dict[tuple[int, int], int] = {}

    for paths in by_digest.values():
        if len(paths) > 1:
            first = index_by_path[paths[0]]
            for path in paths[1:]:
                union(first, index_by_path[path])

    exact_members: dict[int, list[Path]] = defaultdict(list)
    for index, path in enumerate(eligible):
        exact_members[find(index)].append(path)

    representatives: list[tuple[int, Path, int]] = []
    for root_index, paths in exact_members.items():
        sorted_paths = sorted(paths, key=lambda path: str(path).casefold())
        has_exact_copy = len(sorted_paths) > 1
        if has_exact_copy:
            representatives.append((root_index, sorted_paths[0], 0))
        else:
            representatives.append((root_index, sorted_paths[0], 0))

    dhashes: dict[Path, int] = {}
    for _, path, _ in representatives:
        try:
            dhashes[path] = _dhash(path)
        except (OSError, ValueError) as error:
            if on_decode_error is not None:
                on_decode_error(path, error)
            elif on_error is not None:
                on_error(path, error)

    available_representatives = [
        item for item in representatives if item[1] in dhashes
    ]
    for position, (first_root, first_path, _) in enumerate(available_representatives):
        for second_root, second_path, _ in available_representatives[position + 1 :]:
            distance = _hamming_distance(dhashes[first_path], dhashes[second_path])
            if distance <= dhash_threshold:
                perceptual_distances[(find(first_root), find(second_root))] = distance
                union(index_by_path[first_path], index_by_path[second_path])

    components: dict[int, list[Path]] = defaultdict(list)
    for index, path in enumerate(eligible):
        components[find(index)].append(path)

    groups: list[dict[str, object]] = []
    for paths in components.values():
        if len(paths) < 2:
            continue
        sorted_paths = sorted(paths, key=lambda path: str(path).casefold())
        digests = [digest_by_path[path] for path in sorted_paths]
        unique_digests = set(digests)
        if len(unique_digests) == 1:
            match_type = "exact"
            distance = 0
        else:
            match_type = "perceptual"
            component_root = find(index_by_path[sorted_paths[0]])
            distances = [
                distance
                for (first_root, second_root), distance in perceptual_distances.items()
                if find(first_root) == component_root or find(second_root) == component_root
            ]
            distance = min(distances, default=dhash_threshold)

        groups.append(
            {
                "files": sorted_paths,
                "match_type": match_type,
                "distance": distance,
            }
        )

    return sorted(
        groups,
        key=lambda group: str(group["files"][0]).casefold(),
    )
