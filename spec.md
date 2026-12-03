# Photo Match Scanner Specification

## Purpose

Photo Match is a local, read-only command-line application that finds exact
duplicate photo files under a directory. It identifies duplicate files by
comparing SHA-256 content hashes. It must not rename, move, edit, or delete
any scanned files.

The scanner considers only files with supported photo extensions. It does not
perform visual image comparison, metadata comparison, resizing, or perceptual
matching.

## Supported Runtime

- Python 3.10 or newer.
- Local filesystem access is sufficient; no external services or third-party
  runtime dependencies are required.
- Pillow is used for decoding images and calculating perceptual hashes.
- The application is packaged as `photo-match` and exposes the `photomatch`
  command.

## User Interface

### Command Syntax

```powershell
photomatch <folder> [--json <file>]
```

To include resized-image matching, provide a dHash Hamming-distance threshold:

```powershell
photomatch <folder> --distance <threshold> [--json <file>]
```

The package may alternatively be invoked with:

```powershell
python -m photomatch <folder> [--json <file>]
```

### Arguments

- `folder`: Required directory to scan recursively.
- `--json <file>` / `--json=<file>`: Optional path for a JSON duplicate
  report.
- `--distance <threshold>`: Optional nonnegative dHash Hamming threshold.
  When omitted, the CLI preserves exact-SHA-256-only behavior.

The scanner resolves `folder` before scanning. Relative report paths are
resolved by the operating system relative to the current working directory.

### Invalid Root Folder

When `folder` does not exist or does not identify a directory, the CLI reports
the error as a command-line usage error. The program does not begin scanning.

## Scanner API

```python
find_duplicate_photos(
    root: Path,
    on_error: Callable[[Path, OSError], None] | None = None,
) -> list[list[Path]]
```

Perceptual matching is available through:

```python
find_duplicate_images(
    root: Path,
    on_error: Callable[[Path, OSError], None] | None = None,
    on_decode_error: Callable[[Path, OSError], None] | None = None,
    dhash_threshold: int = 4,
) -> list[dict[str, object]]
```

The function resolves `root` and raises `NotADirectoryError` if the resolved
path is not a directory.

When `on_error` is provided, the function calls it for an individual file read
error or directory walk error and continues when possible. When `on_error` is
not provided, the first `OSError` is raised.

## Supported Photo Extensions

File matching is extension-based and case-insensitive. Supported suffixes are:

```text
.3fr .arw .avif .bmp .cr2 .cr3 .dng .erf .gif .heic .heif .iiq
.jpe .jpeg .jpg .kdc .mef .mos .mrw .nef .nrw .orf .pef .png
.raf .rw2 .srw .tif .tiff .webp
```

For example, `.JPG`, `.jpg`, and `.Jpg` are eligible. Files with unlisted
extensions are ignored even if their contents contain image data.

## Scan Behavior

1. Resolve the requested root path.
2. Verify that the resolved root is a directory.
3. Recursively walk the directory and all subdirectories.
4. Inspect regular filenames reported by the directory walk.
5. Ignore filenames whose case-folded suffix is not supported.
6. Read each eligible file in binary mode in chunks of 1 MiB.
7. Calculate an SHA-256 hash from the complete file content.
8. Group eligible files by their lowercase hexadecimal SHA-256 digest.
9. Discard groups that contain only one file.
10. Sort each duplicate group by full path, case-insensitively.
11. Sort duplicate groups by the case-insensitive full path of their first
    entry.
12. Return the duplicate groups as `list[list[Path]]`.

### Chunked Hashing

The SHA-256 implementation must read a file in chunks rather than loading the
entire file into memory. The chunk size is 1,048,576 bytes (1 MiB).

### Resized and Recompressed Image Matching

When perceptual matching is enabled, the scanner first assigns byte-identical
files to exact groups using SHA-256. A representative image is then selected
from each exact group or unmatched file and converted to an 8-by-8 difference
hash (dHash):

1. Decode the image with Pillow and convert it to grayscale.
2. Resize it to 9 by 8 pixels using Lanczos resampling.
3. Compare each pixel with its neighbor to the right.
4. Encode the eight horizontal comparisons for each of eight rows as a
   64-bit integer.

Two representatives match as perceptual duplicates when their dHash Hamming
distance is less than or equal to the configured threshold. The default
threshold is `4`. Negative thresholds are invalid.

Exact matches take precedence. An exact group is reported with
`match_type: "exact"` and `distance: 0`. A mixed exact/perceptual group is
reported with `match_type: "perceptual"` and the minimum qualifying Hamming
distance used to join it.

Perceptual matching does not rename, move, edit, or delete files.

### Equality and Duplicate Semantics

Two files are duplicates when their complete byte sequences produce the same
SHA-256 digest. Byte-identical files in different directories, with different
names, or with different supported extensions are duplicates.

In exact-only mode, SHA-256 matching is the sole duplicate criterion. In
perceptual mode, SHA-256 matching has precedence and dHash matching handles
remaining resized or recompressed candidates. SHA-256 collisions are
theoretically possible and are not separately verified by a byte comparison.

## Error Handling

### File Read Errors

If an eligible file cannot be opened or read, the scanner:

- Reports the file path and `OSError` to `on_error`, when supplied.
- Raises the original `OSError` when no callback is supplied.
- Continues scanning remaining files when callback mode is active.

Skipped unreadable files must not appear in duplicate results.

### Directory Walk Errors

If a directory walk operation fails, the scanner passes an `OSError` and an
affected path to `on_error`, when supplied. When no callback is supplied, the
first walk error is raised.

The CLI supplies a callback that collects errors, allowing the scan to
continue for the rest of the accessible collection.

### CLI Read Errors

For each collected read or walk error, the CLI prints:

```text
Error reading <path>: <error>
```

to standard error. After displaying results or the no-results message, it exits
with status `1` if one or more errors occurred.

### Image Decoding Errors

During perceptual matching, a supported image that cannot be decoded by Pillow
is a non-fatal processing warning. The CLI prints:

```text
Error processing image <path>: <error>
```

to standard error, continues processing remaining images, and does not count
the malformed image as a read error for exit status purposes. Such an image
must not be assigned to an exact or perceptual duplicate group. A 0-byte JPEG
is an image-decoding warning, not a read error.

### JSON Report Write Errors

If writing the requested report fails, the CLI prints an error to standard
error and exits with status `1` without scanning output success. The report
writing error text has this shape:

```text
Error writing report <path>: <error>
```

## Terminal Output

On a successful scan with no duplicate groups, print:

```text
No exact duplicate photos found.
```

On a successful scan with duplicate groups, print one heading for the total
number of groups:

```text
Found <count> duplicate group(s):
```

For each group, print a numbered heading followed by every file path relative
to the resolved scan root:

```text
Group 1:
  relative\path\photo.jpg
```

The CLI must not imply that duplicates will be modified. When JSON output is
also requested, print confirmation after terminal results:

```text
JSON report written to <path>
```

## JSON Report Format

The JSON report uses UTF-8 encoding and pretty-printed JSON with a trailing
newline.

```json
{
  "root": "/resolved/root/path",
  "method": "exact_sha256",
  "duplicate_groups": [
    {
      "files": [
        "relative/path/one.jpg",
        "relative/path/copy.jpg"
      ]
    }
  ]
}
```

Schema rules:

- `root`: Absolute resolved path used for the scan.
- `method` is `exact_sha256` in exact-only mode and
  `exact_sha256_and_dhash` when `--distance` enables perceptual matching.
- `duplicate_groups`: Array of duplicate group objects.
- Each duplicate group contains a `files` array of two or more strings.
- Perceptual-mode groups also contain `match_type` and `distance`.
- `match_type` is `exact` or `perceptual`.
- `distance` is `0` for exact groups and a Hamming distance for perceptual
  groups.
- Every file entry is a path relative to `root`.
- Group and file ordering is deterministic and follows the scanner ordering
  rules.
- Windows JSON paths use the platform's native path representation, including
  backslashes.

## Exit Status

| Situation | Exit status |
| --- | --- |
| Scan completes and no read or report-write errors occur | `0` |
| One or more eligible files cannot be read | `1` |
| Directory walk callback reports one or more errors | `1` |
| One or more supported images cannot be decoded during perceptual matching | `0` (after warning) |
| Requested JSON report cannot be written | `1` |
| Requested root is not a directory | CLI usage error |

## Sorting and Determinism

- Paths within a duplicate group are sorted with `str(path).casefold()`.
- Duplicate groups are sorted with `str(group[0]).casefold()`.
- Sorting must not depend on directory traversal order.
- The JSON report and terminal output must use the same duplicate groups.

## Package Surface

| File | Responsibility |
| --- | --- |
| `src/photomatch/scanner.py` | Recursively walks a directory, filters supported image names, hashes file content, and returns duplicate groups. |
| `src/photomatch/cli.py` | Parses CLI arguments, invokes the scanner, prints results, writes JSON reports, and maps errors to exit statuses. |
| `src/photomatch/__main__.py` | Maps `python -m photomatch` to `main()` and the process exit status. |
| `src/photomatch/__init__.py` | Package entry point. |
| `tests/test_scanner.py` | Unit tests for recursive scanning and scanner edge cases. |
| `tests/test_cli.py` | Unit and integration tests for CLI output, JSON reports, and errors. |

## Acceptance Criteria

1. Scanning a directory containing two supported files with identical bytes
   returns one group containing both resolved paths.
2. Identical bytes in nested directories are matched recursively.
3. Supported extension matching is case-insensitive.
4. Unsupported extensions are ignored even when their bytes match supported
   files.
5. Files containing different bytes do not belong to the same group.
6. A file appearing by itself is omitted from the duplicate result.
7. Missing roots and roots that are files raise `NotADirectoryError`.
8. Callback mode reports file and directory errors without stopping the scan.
9. Default callback mode raises the first read or walk error.
10. Results and groups have deterministic case-insensitive ordering.
11. The CLI prints duplicate groups with paths relative to the scan root.
12. The CLI prints an explicit no-results message when no groups exist.
13. The JSON report has `root`, `method`, and `duplicate_groups` fields.
14. JSON file entries are relative to the resolved root.
15. A read error produces exit status `1`.
16. A JSON report write error produces exit status `1`.
17. The application does not modify, move, rename, or delete any photo files.
18. With perceptual matching enabled, a 0-byte JPEG is logged as a decode
    warning, omitted from results, and does not change the exit status.
19. With perceptual matching enabled, a resized copy at dHash Hamming distance
    less than or equal to the threshold belongs to a perceptual duplicate
    group.
20. Exact SHA-256 groups have `match_type: "exact"` and `distance: 0` in
    perceptual JSON reports.
21. A negative `--distance` value is rejected.
22. The default dHash threshold is `4` for the `find_duplicate_images` API.

## Scope Limits

The current implementation does not provide:

- Automatic deletion or cleanup of duplicates.
- An interactive or graphical interface.
- A configuration mechanism for custom image extensions.
- Metadata extraction or EXIF-based grouping.
- Matching of broadly edited or semantically different images beyond the
  configured dHash distance.
- SHA-256 collision revalidation.