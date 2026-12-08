# Feature: Local Python API

## Status and relationship to other specifications

This is a draft specification for a local Python API that allows the React UI
defined in [`002-react-ui.md`](./002-react-ui.md) to request duplicate scans.
It supplements [`../spec.md`](../spec.md), which remains the authoritative
source for scanner behavior, supported image formats, duplicate matching, and
the current read-only requirement.

Before implementation is considered complete, incorporate accepted API
requirements into `spec.md` and the React integration requirements into
`002-react-ui.md`. Resolve the open decisions below before finalizing the
contract.

## Purpose

Expose Photo Match scan results to the React UI through a Python service
running on the same computer. The API should reuse the existing scanner rather
than implement a separate duplicate-detection algorithm.

## Initial Scope

- Let the user open the operating system's native folder picker and choose a
  folder to scan.
- Create an asynchronous scan job for the selected folder.
- Let the React UI subscribe to job progress and the final scan result.
- Support exact-only scans and, when requested, perceptual matching using the
  scanner's dHash threshold.
- Return duplicate groups and file paths in the formats and ordering defined
  by `spec.md`.
- Return useful validation and scan errors for display by the UI.
- Provide a way for the React UI to determine whether the local service is
  available.
- Do not modify, move, rename, or delete files.

## Local Service and Filesystem Boundaries

- The service is intended for use by a React UI on the same computer.
- It must listen only on a loopback interface; it must not be exposed to the
  local network or the public internet.
- The service may scan only a folder the user intentionally selected for the
  current scan.
- The service must not expose general-purpose filesystem read, write, move,
  rename, or delete operations.
- Browser-origin access must be restricted to the application's trusted UI
  origin. Wildcard cross-origin access is not allowed.
- The API is read-only. File deletion is a separately scoped future feature
  and is prohibited by the current application requirements.
- API errors and logs must not include image contents.

## Proposed API Contract

The following routes are a starting proposal, not yet a finalized interface:

### `GET /api/health`

Returns whether the local API is available.

Proposed success response:

```json
{
  "status": "ok"
}
```

### `POST /api/folders/pick`

Opens the operating system's native directory picker so the user can choose a
folder. This route selects a directory, not an individual image; scans include
the selected directory and its subdirectories.

The route must be called in response to an explicit user action in the trusted
React UI. The API returns the selected path in the host operating system's
native format.

Proposed response when a folder is selected:

```json
{
  "cancelled": false,
  "path": "C:\\Users\\you\\Pictures"
}
```

Proposed response when the user cancels the picker:

```json
{
  "cancelled": true,
  "path": null
}
```

Cancellation is a normal outcome, not an API error. The React UI must not start
a scan when the picker is cancelled. When a folder is selected, the UI passes
the returned `path` as `root` in a subsequent `POST /api/scans` request.

### `POST /api/scans`

Creates a scan job for the folder selected by the user. The request returns
without waiting for the scan to finish.

Proposed request:

```json
{
  "root": "C:\\Users\\you\\Pictures",
  "distance": 4
}
```

- `root` is required and identifies the selected scan directory.
- `distance` is optional. If omitted, perform exact SHA-256 matching only. If
  provided, perform exact matching followed by dHash matching using that
  nonnegative threshold.

Proposed accepted response (`202 Accepted`):

```json
{
  "scan_id": "scan-identifier",
  "status": "queued"
}
```

### `GET /api/scans/{scan_id}/events`

Subscribes the React UI to updates for a scan job. The subscription must
provide job state changes, progress updates when available, non-fatal
diagnostics, and the final result or failure. Updates must include the
`scan_id` so clients can associate them with the correct job.

The final successful update contains the result fields defined by `spec.md`:
`root`, `method`, `duplicate_groups`, and any relevant diagnostics. Paths in
`files` are relative to the resolved root, as in the existing JSON report.
The exact event format and reconnection behavior are open decisions.

### `GET /api/scans/{scan_id}`

Returns the current state of a scan job and, once complete, its final result.
This supports the UI when it reconnects or needs to recover the current state
after a subscription interruption.

Proposed job states:

- `queued`: accepted but not yet started.
- `running`: scanner is processing the selected folder.
- `completed`: scan finished; result is available.
- `failed`: scan could not complete because of a fatal error.

Non-fatal read errors and image decode warnings must follow `spec.md`; they
must not turn an otherwise completed scan into a failed job.

## Error Behavior

- Invalid JSON or invalid request fields must receive a client-error response.
- A missing path or a path that is not a directory must be reported as a
  client error; it must not start a scan.
- An unknown `scan_id` must be reported as not found.
- File read and directory walk errors must follow `spec.md` and be represented
  in job updates and the final result in a form the UI can display.
- Image decode warnings must remain non-fatal, consistent with `spec.md`.
- Unexpected server failures must not be returned as successful empty scan
  results.
- Responses must not expose stack traces or unrelated local filesystem
  details.

## Open Decisions

1. Should job updates use Server-Sent Events (recommended for this
   one-directional stream) or another subscription transport?
2. What progress fields can the scanner report, and at what granularity?
3. How long should completed or failed job results remain available?
4. How is the Python service started and stopped with the React application?
5. Which HTTP framework and port-selection strategy should be used?
6. What authentication or request validation is needed in addition to
   loopback binding and origin restrictions?
7. What is the exact schema for file-read errors, decode warnings, and partial
   scan results?
8. Should the API be versioned from its first release?

## Acceptance Criteria

- **API-AC-1:** The React UI can determine whether the local API is available.
- **API-AC-2:** In response to an explicit user action, the API opens a native
  folder picker and returns the selected directory path.
- **API-AC-3:** Cancelling the folder picker does not start a scan and is not
  reported as an API failure.
- **API-AC-4:** A valid scan request creates a job and returns its identifier
  without waiting for the scan to finish.
- **API-AC-5:** The React UI can subscribe to the job and receive progress,
  diagnostics, and a terminal completed or failed update.
- **API-AC-6:** A completed job exposes the resolved root, matching method,
  duplicate groups, and paths relative to the root.
- **API-AC-7:** When perceptual matching is requested, results include the
  match type and distance defined by `spec.md`.
- **API-AC-8:** Invalid roots and malformed requests are reported as errors,
  not as empty successful results.
- **API-AC-9:** Read and decode errors follow the handling rules in `spec.md`
  and are returned in a UI-consumable form.
- **API-AC-10:** The service listens only on loopback and does not permit
  wildcard cross-origin access.
- **API-AC-11:** The API does not modify, move, rename, or delete any files.
