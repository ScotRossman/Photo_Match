## Enhancement: Locate duplicate images that have been resized

## Detection Rules
* ** precidence
1. Group exact `SHA-256` duplicate first (`match_type: "exact"`).
2. Use `dhash` comparison on unique images or one representative of exact groups.
    2 images match as resized dupilcates if the `dhash` hamming distance is <= 4.  This distance can be configured but default is 4.

## Default rules for keep
    All files will be kept as is and will not be deleted the application will only group and display the images that are the same.

## Acceptance criteria
 **AC-1:** Given two identical `.jpg` files with different filenames, both are grouped under `match_type: "exact"` with `distance: 0`.
* **AC-2:** Given an original image and a resized/recompressed copy, they are grouped under `match_type: "perceptual"` when Hamming distance $\le$ threshold.
* **AC-3:** Given a 0-byte `.jpg` file, the scanner logs an error and exits `0` after processing remaining valid files.