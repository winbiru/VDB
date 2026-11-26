# VDB Wire Protocol v1 — experimental

The standalone V++ server is launched using `./vdb server --db /absolute/path/catalog.json --port 8686 --allow-insecure-listen`. A new catalog is created if missing. The launcher prints an ephemeral token only when generating one for interactive development. Set `VDB_SERVER_TOKEN` before starting the server to supply a stable token without printing it. Each query uses the existing `vdb` CLI, which handles catalog locking and atomic publication. Use `--client-timeout-ms 1000..300000` to configure each connection's inactivity and write timeout in milliseconds (default 30000). Idle and partial-frame connections are closed after the timeout. Raw TCP uses short receive slices and retains partial frames between slices; native TLS applies the configured socket timeout during handshake and subsequent requests. This timeout does not impose a total lifetime or total request deadline.

**Security boundary.** Both the raw TCP and native TLS listeners bind `INADDR_ANY`. Launch the native TLS server with `./vdb server --db catalog.json --port 8686 --tls-cert server-cert.pem --tls-key server-seed.bin --client-timeout-ms 300000`. It accepts a single Ed25519 PEM leaf certificate directly signed by a trusted CA and a matching 32-byte binary Ed25519 seed. The listener uses TLS 1.3 with X25519 and ChaCha20-Poly1305. TLS authentication precedes the VDB token handshake, and malformed TLS handshakes are rejected. TLS and `--allow-insecure-listen` are mutually exclusive. The server has no per-user privileges, client certificate authentication, session resumption or bound-host argument. The raw TCP mode sends the bearer token in cleartext and requires explicit `--allow-insecure-listen` in an isolated development environment. The native TLS implementation remains experimental.

## Framing

Each frame starts with an unsigned four-byte big-endian length, followed by exactly that number of bytes of UTF-8 JSON. Allowed payload sizes are **1–1,048,576 bytes** in both directions. Byte order applies only to the frame length. TCP may split or combine frames arbitrarily. A malformed length or truncated frame terminates the current connection. No compression, streaming, or binary scalar encoding is supported in v1.

Each message is one JSON object. The `id` field is a nonnegative integer supplied by the client and echoed by the server. All responses include `ok` and `id`. Each connection must send a `hello` first.

```
Client: {"type":"hello","id":1,"version":1,"token":"<session token>"}
Server: {"type":"hello","id":1,"ok":true,"version":1,"capabilities":["query","query_params","multiple_results","ping","use_database","transactions"],"max_frame_bytes":1048576}

Client: {"type":"ping","id":2}
Server: {"type":"pong","id":2,"ok":true}

Client: {"type":"use_database","id":3,"database":"demo"}
Server: {"type":"database","id":3,"ok":true,"database":"DEMO"}

Client: {"type":"query","id":4,"sql":"SHOW DATABASES;"}
Server: {"type":"result","id":4,"ok":true,"results":[...CLI result objects...]}

Client: {"type":"query","id":5,"sql":"INSERT INTO names VALUES (?, ?);","params":[2,"O'Reilly"]}
Server: {"type":"result","id":5,"ok":true,"results":[...CLI result objects...]}

Client: {"type":"begin","id":6}
Server: {"type":"transaction","id":6,"ok":true,"state":"active"}

Client: {"type":"query","id":7,"sql":"INSERT INTO names VALUES (3, 'staged');"}
Server: {"type":"result","id":7,"ok":true,"results":[...CLI result objects...]}

Client: {"type":"commit","id":8}
Server: {"type":"transaction","id":8,"ok":true,"state":"committed"}

Client: {"type":"begin","id":9}
Server: {"type":"transaction","id":9,"ok":true,"state":"active"}

Client: {"type":"rollback","id":10}
Server: {"type":"transaction","id":10,"ok":true,"state":"rolled_back"}

Client: {"type":"close","id":11}
Server: {"type":"close","id":11,"ok":true}
```

An invalid version or token sends `HANDSHAKE_FAILED` and closes the connection. Malformed JSON, an invalid request ID, an invalid SQL field, or an invalid database identifier sends `INVALID_REQUEST` (the request ID is 0 when it cannot be validated). An unknown message sends `UNKNOWN_REQUEST`. A database name that passes syntax validation but does not exist sends `DATABASE_ERROR`. Invalid SQL or a CLI failure sends `QUERY_ERROR`. Oversized query output or a result too large to frame sends `RESULT_TOO_LARGE`. Errors follow `{"id":2,"ok":false,"error":{"code":"QUERY_ERROR","sqlstate":"HY000","message":"..."}}`.

SQL result objects are the existing VDB CLI JSON output, including SQL column information and data values when returned by the engine. JSON `null` maps to SQL NULL where provided by the engine. Multiple statements submitted in **one** `query` execute as one CLI batch. Outside a wire transaction, each query is independently committed or rolled back by CLI execution. The server starts each connection in `DEFAULT`. Use `use_database` to select an existing database for subsequent requests on that connection. Database names are ASCII SQL identifiers (`[A-Za-z_][A-Za-z0-9_]*`) and are normalized to uppercase. A failed selection preserves the previous database. The server reapplies selection to each CLI batch and removes its internal `USE` result from the response. SQL `USE` statements inside `query` affect only that batch, so use the dedicated operation to persist selection across requests. If another connection removes a selected database, subsequent queries can fail until it is selected again. Each new connection starts from `DEFAULT`.

`query` accepts an optional `params` JSON array, with positional `?` placeholders. Supported values are JSON string, integer, decimal real, boolean and null. The server converts each value into a SQL literal with quote-doubling for strings, keeps `?` inside single-quoted SQL strings (including doubled quotes) and `--` line comments intact, and requires the number of values to match the number of placeholders. JSON `true` and `false` are represented by the V++ JSON runtime as numeric `1` and `0`, which VDB accepts for SQL BOOLEAN columns. Invalid parameters and mismatched counts return `INVALID_REQUEST`. Decimal numbers using exponent notation, nonfinite numbers, arrays and objects are unsupported. Placeholder binding is performed once per request before passing the SQL batch to the CLI. Identifiers, table names and SQL fragments cannot be bound as values. The advertised `query_params` capability indicates this limited substitution support, and does not imply engine-level prepared statement handles or a cache of compiled statements.

## Transactions across requests

`begin`, `commit`, and `rollback` operate on the current TCP session. `begin` creates a private copy of the entire catalog. All subsequent queries and database selection checks on this connection use that private catalog, so the client reads its own uncommitted changes. `commit` compares the original catalog bytes to the current catalog under the catalog lock, then publishes the staged catalog by atomic rename. If another writer changes the underlying catalog before commit, the server discards the stage and returns `TRANSACTION_CONFLICT`. The session stays usable after the error and can start a new transaction. `rollback` discards the private catalog. Closing, disconnecting or timing out while a transaction is active discards it automatically.

Only one transaction can be active per session. A nested `begin`, `commit` without an active transaction, or `rollback` without an active transaction returns `TRANSACTION_ERROR`. SQL transaction-control statements embedded in `query` are rejected while a wire transaction is active. The transaction state is kept per connection. The TCP server retains independent sessions across up to 64 open connections; the conflict check catches changes by other sessions and independent CLI processes. This implementation provides optimistic whole-catalog conflict detection, with no per-row isolation, savepoints, WAL/MVCC, crash recovery of abandoned stage directories, or transaction time limit. Transactions can be retried from a new `begin` after a conflict.

Engine-level prepared statements, parallel query execution, cancellation and true streaming remain pending. Verified TLS client transport is available through the native TLS listener. A result that exceeds the frame limit produces an error response. Raw TCP interleaves requests across up to 64 connections, including idle connections; queries and response writes still execute synchronously. The experimental native TLS listener handles one connection at a time.

After a successful `hello`, clients can send `ping` at any point between requests to receive `pong` with the same ID. It verifies responsiveness of the active connection and does not execute SQL and counts as connection activity. The `ping` capability is advertised in `hello`.

## Independent application example

Start the server with the command above. Copy its token into the client environment and run:

```sh
VDB_SERVER_TOKEN='<printed token>' python3 examples/vdb_client.py --port 8686 --sql 'SHOW DATABASES;'
VDB_SERVER_TOKEN='<printed token>' python3 examples/vdb_client.py --port 8686 --database demo --sql 'SHOW TABLES;'
```

The Python file demonstrates framing and handshake using only the Python standard library. Parameterized requests can be sent with `client.query("SELECT label FROM names WHERE id = ?;", [2])`. Use `client.begin()`, `client.commit()`, and `client.rollback()` for multi-request transactions. For native TLS, pass `--tls` to the sample CLI or construct `VDBClient(host, port, token, tls=True, ca_file="/path/to/ca.pem")`. The TLS client uses Python's default trust store unless an explicit CA bundle is supplied, and validates both the certificate and hostname.

Connect directly to the native TLS listener using a trusted CA and a hostname matching the certificate SAN:

```sh
VDB_SERVER_TOKEN='<server token>' ./vdb server --db catalog.json --port 8686 --tls-cert /path/to/server-cert.pem --tls-key /path/to/server-seed.bin --client-timeout-ms 300000
# In another terminal:
VDB_SERVER_TOKEN='<server token>' python3 examples/vdb_client.py --host localhost --port 8686 --timeout 300 --tls --ca-file /path/to/trusted-ca.pem --sql 'SHOW DATABASES;'
```

The integration suite uses the native listener with a temporary Ed25519 certificate and exercises trusted CA, mismatched hostname, untrusted CA, rollback and commit, and native VDBC TLS authentication.

The experimental native V++ client is in `driver/vdb_client.vi` with a runnable example at `examples/vdb_native_client.vi`. Build the example using `make VPP=/path/to/VPP build/vdb-native-client-example`, then run it with `VDB_SERVER_TOKEN`, optionally `VDB_HOST` and `VDB_PORT`. Its API supports `ping()`, `chọn database(tên)`, `truy vấn(sql)`, `truy vấn tham số(sql, danh sách)`, `bắt đầu giao dịch()`, `xác nhận giao dịch()`, `hoàn tác giao dịch()` and `đóng()`. Set the TLS argument in `Kết Nối VDB(host, port, token, timeout, dùng_tls, tệp_ca)` to true and configure a single Ed25519 PEM CA certificate via `tệp_ca` or `VDB_TLS_CA_FILE`. The V++ TLS 1.3 implementation authenticates the DNS hostname and certificate chain before sending the token. The Python client exposes matching `ping()`, `use_database()`, `query()`, `begin()`, `commit()` and `rollback()` methods and has working TLS transport.

## VDBC — native V++ connectivity API

The official V++ application-facing API is **VDBC (Vietnam Database Connectivity)**, implemented in `driver/vdbc.vi` on top of `driver/vdb_client.vi`. It does not require a Java runtime. Applications connect with `Kết Nối VDBC(url, token)` using `vdbc:vdb://host:port/database` for raw TCP. Use `vdbc:vdb+tls://host:port/database` with `VDB_TLS_CA_FILE` or the fourth argument of `Kết Nối VDBC(url, token, timeout, tệp_ca)` for TLS 1.3. The URL scheme is case-insensitive. Legacy `vdbc://` and `vdbc+tls://` schemes remain supported. The current experimental pure V++ TLS provider requires a DNS SAN matching the hostname, an Ed25519 certificate chain, a single PEM CA trust anchor, X25519 and ChaCha20-Poly1305. TLS setup failures raise `TLS_ERROR` (`08001`) without plaintext fallback. The default port is `8686` and the default database is `DEFAULT`. The URL parser currently accepts ASCII hostnames and IPv4 for TCP, but not IPv6 or query parameters. TLS requires a matching DNS hostname.

`Kết Nối VDBC` exposes `ping()`, `truy vấn(sql)`, `truy vấn tham số(sql, params)`, `chọn database(name)`, `chuẩn bị(sql)`, `bắt đầu giao dịch()`, `xác nhận giao dịch()`, `hoàn tác giao dịch()` and `đóng()`. The `chuẩn bị(sql)` call constructs a client-side `Câu Lệnh VDBC` with `gắn(position, value)` (one-based), `thực thi()`, `xóa tham số()` and `đóng()`. A statement checks that all positional parameters have been assigned before execution, and can be rebound and executed multiple times. It does **not** allocate server-side prepared statement handles. The server performs escaped SQL-literal substitution for each request, as specified above.

The opt-in **VDBC ResultSet** in `driver/vdbc_result.vi` uses `Tập Kết Quả VDBC`, returned by `truy vấn kết quả(sql)`, `truy vấn tham số kết quả(sql, params)` or `Câu Lệnh VDBC.thực thi kết quả()`. Existing query and execute methods continue returning raw result lists. The result set starts on the first result of a batch, with the row cursor before its first row. `tiếp()` advances one row, `lấy(indexOrName)` reads the current row by **1-based column index** or case-insensitive name, and `là null(indexOrName)` checks SQL NULL. `số hàng()`, `số cột()`, `tên cột(index)`, `số hàng ảnh hưởng()`, and `số kết quả()` expose metadata. `tiếp kết quả()` switches to the next result in a multi-statement batch, resetting the row cursor. `đóng()` makes subsequent reads invalid. The result is materialized in memory, bounded by the wire frame limit, and has no streaming capability.

`driver/vdbc_exception.vi` defines the native V++ exception object `Ngoại Lệ VDBC` with `code`, `sqlstate`, `message`, `thông điệp()` and `dữ liệu()`. Catch it using `thử { ... } bắt lỗi(e) { in e.thông điệp(); }`. The VDBC layer retains the server's `code` and `sqlstate` when provided, and produces structured local errors such as `INVALID_URL` (`22023`), `INVALID_PARAMETER` (`07009`), `MISSING_PARAMETER` (`07001`), `CLOSED_CONNECTION` (`08003`), `CLOSED_STATEMENT` (`HY010`), `INVALID_CURSOR` (`24000`), and `COLUMN_NOT_FOUND` (`42S22`). Unrecognized transport errors become `CONNECTION_ERROR` during connect or `DRIVER_ERROR` during a request (`HY000`). SQLSTATE values from the server reflect its current protocol implementation. The lower-level `driver/vdb_client.vi` retains string exceptions for existing direct users, and includes SQLSTATE in the server-error string. Uncaught V++ object exceptions render generically, so application entry points should catch and print `e.thông điệp()`.

`driver/vdbc_metadata.vi` adds the V++ `Siêu Dữ Liệu VDBC` API through `connection.siêu dữ liệu()`. `danh sách database()` returns an array of database names from `SHOW DATABASES`. `danh sách bảng()` returns table names from `SHOW TABLES` in the **current session database**. `danh sách cột(table)` uses `DESCRIBE` and returns an array of objects with keys `name`, `type`, `size`, `not_null`, `unique`, and `primary_key`. The `size` field corresponds to VDB's `LIMIT` metadata value (zero for types without a declared VARCHAR limit). Constraint flags are validated and normalized to V++ `đúng/sai` values, currently represented as integers `1/0` by the runtime; invalid flags raise `INVALID_METADATA`. `table` must be an ASCII identifier of the form `[A-Za-z_][A-Za-z0-9_]*` and is uppercased before interpolation into the `DESCRIBE` SQL. Invalid identifiers raise `INVALID_IDENTIFIER` (`42000`), while malformed result shapes raise `INVALID_METADATA` (`HY000`). All operations use existing query messages. There is no additional wire message for metadata. Each call reads the catalog afresh and follows `chọn database` on the connection; a closed connection raises `CLOSED_CONNECTION`.

Build and run an independent V++ application with the token from the server:

```sh
make VPP=/path/to/VPP build/vdbc-application
VDB_SERVER_TOKEN='<server token>' VDBC_URL='vdbc:vdb://127.0.0.1:8686/DEFAULT' ./build/vdbc-application
```

The example source is `examples/vdbc_application.vi`. Offline parser/placeholder tests are in `tests/vdbc_offline.vi`, and end-to-end prepared-style binding tests are in `tests/vdbc_integration.vi`. `make test-server` builds and runs these against the V++ TCP server. JDBC compatibility adapters, if developed, are separate ecosystem integrations built around the VDB protocol.

Build with `make VPP=/path/to/VPP build/vdb-server`. Run both the V++ byte/UTF-8 roundtrip test and Python framing/client-contract tests without network access using `make VPP=/path/to/VPP test-server-offline`. Run the full TCP integration suite with `make VPP=/path/to/VPP test-server` when the environment permits socket binding. The full suite additionally checks protocol framing, Unicode, invalid requests, disconnects, and successive client connections against a running VDB server. A successful build or offline check alone does not establish TCP interoperability.
