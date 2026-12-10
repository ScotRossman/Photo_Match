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

The following routes are a starting proposal, not yet a finalized interface.
The initial API will use the unversioned `/api` route prefix. API versioning
is not required for the initial release; introduce it later if compatibility
needs make it necessary.

### Selected transport and framework

The local Python HTTP service will use FastAPI. The React UI will receive scan
updates over Server-Sent Events (SSE) from
`GET /api/scans/{scan_id}/events`. Each SSE message carries a JSON event with
the `scan_id` and event type described below. Each scan runs in a background
worker and publishes structured events to a per-job asynchronous queue. Events
are buffered while a scan is active so the UI can subscribe after
`POST /api/scans` returns without missing early updates. Only the latest scan
is retained in memory. Its event ring buffer is discarded at a terminal
state, while its final snapshot remains available until a new scan starts or
the service exits. Event replay after a reconnect remains to be decided.

### Selected lifecycle and port behavior

- In development, Vite proxies API requests to the Python service on a fixed
  local development port. The Python service listens on loopback only.
- In packaged/local use, the Python process binds to `127.0.0.1:0`, serves the
  built React `dist/` files, and opens the UI at the assigned loopback URL.
- On `SIGINT` or `SIGTERM`, the service sets a shared `threading.Event` to
  request worker shutdown and joins scan workers for up to 3 seconds.

### Selected authentication and path validation

- At launch, the service mints one secret with
  `secrets.token_urlsafe(32)`. The trusted UI exchanges it once for an
  `HttpOnly`, `SameSite=Strict`, `Path=/api` session cookie so the browser's
  native `EventSource` can authenticate the SSE request.
- Authenticated API operations, including scan event streams, require the
  session cookie. State-changing `POST` requests also require an
  `X-App-Intent` header with a route-specific value (for example, `scan`).
- Browser-origin access is limited to the trusted UI origin; wildcard CORS is
  prohibited.
- The service canonicalizes `root` before validation, rejects paths containing
  NUL bytes, and does not follow symlinks in API scans. Symlinked roots,
  directories, and file entries are not scanned.

### `POST /api/auth/session`

Exchanges the per-launch secret for the session cookie. The secret is accepted
only once. The trusted UI sends it in the request body:

```json
{
  "secret": "per-launch-secret"
}
```

On success the service sets the session cookie and does not return the secret.
This bootstrap route uses `X-App-Intent: session`.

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
without waiting for file hashing or duplicate matching to finish. The API
generates a unique `scan_id`, creates the job's event queue, starts a background
worker, and immediately returns `202 Accepted`.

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
- Only one scan may be queued, running, or cancelling at a time. While one is
  active, a new scan request is rejected with `409 Conflict`. Once the current
  scan is terminal, a new scan may start and replaces the retained snapshot.

Proposed accepted response (`202 Accepted`):

```json
{
  "scan_id": "scan-identifier",
  "status": "queued"
}
```

### `GET /api/scans/{scan_id}/events`

Subscribes the React UI to updates for a scan job. The subscription must
provide the eligible-file total before matching begins, duplicate-group
updates as groups are found, job state changes, non-fatal diagnostics, and the
final result or failure. Updates must include the `scan_id` so clients can
associate them with the correct job.

The final successful update contains the result fields defined by `spec.md`:
`root`, `method`, `duplicate_groups`, and any relevant diagnostics. Paths in
`files` are relative to the resolved root, as in the existing JSON report.
The exact wire format and reconnection behavior are open decisions. While the
job is active, buffered events must remain available for a later subscription.
After termination the event ring buffer is discarded; `GET /api/scans/{scan_id}`
remains the source for the retained final snapshot.

#### Required scan events

Before hashing files or matching duplicates, the job enumerates supported
image files under the selected root. The count includes eligible files that
may later fail to read or decode.

After enumeration, emit a `scan_started` event containing:

```json
{
  "scan_id": "scan-identifier",
  "type": "scan_started",
  "files_to_scan": 1250,
  "duplicate_groups_found": 0
}
```

Each time a distinct duplicate group is identified, emit a
`duplicate_group_found` event containing the updated total number of distinct
duplicate groups and the group:

```json
{
  "scan_id": "scan-identifier",
  "type": "duplicate_group_found",
  "duplicate_groups_found": 1,
  "group": {
    "files": [
      "Family\\photo.jpg",
      "Backup\\photo-copy.jpg"
    ],
    "match_type": "exact",
    "distance": 0
  }
}
```

`duplicate_groups_found` counts groups, not matching pairs or files. Emit one
`duplicate_group_found` event per distinct group, after its membership and
match type are known. The count starts at zero and increases by one for each
such event. If no groups are found, no `duplicate_group_found` event is sent.
The completed result remains authoritative and must agree with the groups
reported in these events.

While files are being processed, the worker emits `scan_progress` events with
the number of eligible files processed and the total from `scan_started`:

```json
{
  "scan_id": "scan-identifier",
  "type": "scan_progress",
  "files_processed": 325,
  "files_to_scan": 1250
}
```

Non-fatal read errors and image-decode warnings are emitted as diagnostic
events and do not stop the scan, consistent with `spec.md`.

On successful completion, emit one terminal `complete` event containing
`scan_id`, `type: "complete"`, `status: "completed"`, and the final result
fields. On a fatal error, emit one terminal `failed` event with a safe,
UI-displayable error. A terminal event is the last event for the job; the
server then closes that SSE response.

### `POST /api/scans/{scan_id}/cancel`

Requests cancellation of a queued or running scan. The API sets a cancellation
flag for the worker and returns without waiting for it to stop:

```json
{
  "scan_id": "scan-identifier",
  "status": "cancelling"
}
```

The worker checks the flag while processing and stops cooperatively. A
successful cancellation emits one terminal `cancelled` event containing
`scan_id`, `type: "cancelled"`, and `status: "cancelled"`, then closes the
event stream. Cancellation is a normal outcome, not a scan failure. The UI
closes its `EventSource` after receiving any terminal event to prevent
automatic reconnection. An unknown `scan_id` returns not found. A cancellation
request for a terminal job does not change its result.

### `GET /api/scans/{scan_id}`

Returns the current state of a scan job and, once complete, its final result.
This supports the UI when it reconnects or needs to recover the current state
after a subscription interruption. Once enumeration is complete, the response
also includes `files_to_scan` and `duplicate_groups_found`.

Proposed job states:

- `queued`: accepted but not yet started.
- `running`: scanner is processing the selected folder.
- `cancelling`: cancellation was requested and the worker is stopping.
- `completed`: scan finished; result is available.
- `failed`: scan could not complete because of a fatal error.
- `cancelled`: scan stopped after a cancellation request.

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
- Cancellation is cooperative and must not modify, move, rename, or delete
  scanned files.
- Unexpected server failures must not be returned as successful empty scan
  results.
- Responses must not expose stack traces or unrelated local filesystem
  details.

## Open Decisions

1. How is the per-launch secret delivered to the trusted UI?
2. What is the exact schema for file-read errors, decode warnings, and partial
   scan results?
3. What event replay behavior is required when the React UI reconnects?
4. What exact fixed port should the Python service use in development?
5. Should `/api/health` require the session cookie?

## Acceptance Criteria

- **API-AC-1:** The React UI can determine whether the local API is available.
- **API-AC-2:** In response to an explicit user action, the API opens a native
  folder picker and returns the selected directory path.
- **API-AC-3:** Cancelling the folder picker does not start a scan and is not
  reported as an API failure.
- **API-AC-4:** A valid scan request creates a job and returns its identifier
  without waiting for the scan to finish.
- **API-AC-5:** Before matching begins, a `scan_started` event reports the
  number of supported image files found under the selected root.
- **API-AC-6:** A completed job exposes the resolved root, matching method,
  duplicate groups, and paths relative to the root.
- **API-AC-7:** Each distinct duplicate group causes one
  `duplicate_group_found` event containing the group and the updated
  `duplicate_groups_found` count.
- **API-AC-8:** The React UI can subscribe to job state changes, diagnostics,
  match events, and a terminal completed, failed, or cancelled update over
  SSE while the scan is active; after termination, the final snapshot is
  recoverable from `GET /api/scans/{scan_id}`.
- **API-AC-9:** When perceptual matching is requested, results include the
  match type and distance defined by `spec.md`.
- **API-AC-10:** Invalid roots and malformed requests are reported as errors,
  not as empty successful results.
- **API-AC-11:** Read and decode errors follow the handling rules in `spec.md`
  and are returned in a UI-consumable form.
- **API-AC-12:** The service listens only on loopback and does not permit
  wildcard cross-origin access.
- **API-AC-13:** The API does not modify, move, rename, or delete any files.
- **API-AC-14:** `POST /api/scans` creates a background job and returns its
  `scan_id` with `202 Accepted` without waiting for scanning to finish.
- **API-AC-15:** While a scan is active, events emitted before an SSE
  subscription are delivered in order; after termination, the final snapshot
  remains available through `GET /api/scans/{scan_id}`.
- **API-AC-16:** The worker emits structured progress events while processing
  eligible files.
- **API-AC-17:** A scan ends with exactly one terminal `complete`, `failed`,
  or `cancelled` event, after which the SSE response closes.
- **API-AC-18:** `POST /api/scans/{scan_id}/cancel` requests cooperative
  cancellation; the UI closes its `EventSource` after receiving a terminal
  event.
- **API-AC-19:** The service retains only the latest scan snapshot, discards
  its event ring buffer on a terminal state, and retains the snapshot until a
  new scan starts or the process exits.
- **API-AC-20:** Development uses a fixed loopback service port behind the
  Vite proxy; packaged/local use binds to `127.0.0.1:0`, serves `dist/`, and
  opens the assigned loopback URL.
- **API-AC-21:** On `SIGINT` or `SIGTERM`, the service signals worker shutdown
  with a `threading.Event` and joins workers for at most 3 seconds.
- **API-AC-22:** The one-time launch secret is exchanged for an
  `HttpOnly`, `SameSite=Strict`, `Path=/api` cookie; authenticated operations
  require that cookie and state-changing `POST`s require `X-App-Intent`.
- **API-AC-23:** API scan roots are canonicalized, NUL-containing paths are
  rejected, and symlinked roots, directories, and file entries are not
  followed.
- **API-AC-24:** A scan request received while another scan is queued,
  running, or cancelling is rejected with `409 Conflict`; a later accepted
  scan replaces the previous terminal snapshot.
