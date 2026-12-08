# Feature: React Duplicate Results UI

## Status and relationship to `spec.md`

This feature specification defines the initial results-display scope and a
future curation direction for a React user interface. It supplements the
application requirements in
[`../spec.md`](../spec.md). When this feature is accepted, update `spec.md` to
incorporate the UI behavior and remove or revise its statement that the
application has no graphical interface.

The scanner and duplicate definitions in `spec.md` remain authoritative. This
feature does not change how Photo Match detects duplicates.

## Purpose

Provide a React interface that presents the duplicate results returned by
Photo Match. A user must be able to see each duplicate group, each image file
in that group, and the path to that file.

The UI is read-only. It must not move, rename, edit, or delete image files.

## Initial Scope

The initial feature is limited to displaying a completed scan's duplicate
results:

- Show each duplicate group separately.
- Show every file in each group as an individual item.
- Display the full filesystem path for every item.
- Preserve the scanner's deterministic group and file ordering.
- Display the match type and distance when the scan result provides them.
- Show an explicit empty state when there are no duplicate groups.

This specification does not yet define how users choose a folder, start a
scan, or how the React application receives scan results from the Python
application. Those integration details must be specified before implementing
the end-to-end UI.

## Result Data

The UI must support the duplicate-group data produced by Photo Match:

- Each group contains two or more image files.
- Exact-only results contain file paths.
- Perceptual results may also identify `match_type` (`exact` or
  `perceptual`) and `distance`.
- File order and group order follow the scanner's sorting rules.

When consuming the existing JSON report, each file path is relative to `root`.
The UI must display a full path by resolving that relative path against the
report's `root`. It must not display a relative path as if it were the full
filesystem path.

## Display Requirements

1. Present a distinct section for every duplicate group.
2. Within each section, render one item per file in the group.
3. Each item must visibly show the file's full path. The displayed value must
   include the directory as well as the filename.
4. Do not truncate or hide path characters in a way that prevents a user from
   accessing the full path. If visual truncation is used, provide a way to
   inspect or copy the complete path.
5. Where available, identify whether a group is an exact or perceptual match
   and show its distance.
6. If the result has no duplicate groups, show a clear message that no
   duplicates were found.
7. Keep the results in the order supplied by the scanner.
8. Do not imply that any file has been changed or will be automatically
   removed.

## Future Direction: Keep One and Remove the Others

A later phase is expected to let the user choose one image in a duplicate
group to keep and delete the other images in that group. This is a future
direction only; it is not part of the initial read-only results UI and must not
be implemented under the current requirements.

Before implementing this phase:

- Update `spec.md`, whose current application requirements prohibit deleting
  scanned files.
- Define whether deletion is permanent or moves files to the operating
  system's recycle bin/trash.
- Specify confirmation, cancellation, and behavior when a file has changed or
  become unavailable since the scan.
- Define how the UI refreshes or reports partial failure after deletion.

The future workflow must be initiated explicitly by the user. Merely scanning
or selecting a file to keep must never delete anything.

## Out of Scope for the Initial UI

- Starting or configuring a scan.
- Defining an HTTP API or other frontend/backend transport.
- Image thumbnails or full-size previews.
- Selecting a keeper or deleting files.
- Sorting, filtering, or searching results in the UI.
- Changing duplicate detection behavior or supported image formats.

## Acceptance Criteria

- **UI-AC-1:** Given a scan result with duplicate groups, the UI displays each
  group separately.
- **UI-AC-2:** Every file in each group is displayed as an individual item
  with its full filesystem path.
- **UI-AC-3:** Given report-relative file paths, the displayed full paths are
  resolved against the report's `root`.
- **UI-AC-4:** If a path is visually shortened, the user can still inspect or
  copy its complete value.
- **UI-AC-5:** When match metadata is present, the UI displays the match type
  and distance.
- **UI-AC-6:** Given an empty duplicate-groups list, the UI displays a clear
  no-duplicates message.
- **UI-AC-7:** The UI does not alter any image files.
