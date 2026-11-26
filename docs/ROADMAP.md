# VDB — Checklist phát triển toàn hệ sinh thái

Cập nhật: 26/11/2026. Baseline: VDB 0.1.0, nhánh `Developer`.

Mục tiêu: phát triển VDB từ MVP thành hệ quản trị cơ sở dữ liệu quan hệ độc lập, có khả năng phục hồi, xử lý đồng thời, bảo mật, quản trị và tích hợp ứng dụng doanh nghiệp. Engine, server và VDBC native tiếp tục được phát triển bằng V++; các adapter bên ngoài sử dụng ngôn ngữ/API tương ứng. Tài liệu này là kế hoạch thực hiện, không phải cam kết tính năng production hay lịch phát hành.

## Quy ước theo dõi

- `[x]`: có triển khai ở baseline, với giới hạn được ghi rõ. Không đồng nghĩa đã nghiệm thu production.
- `[ ]`: chưa hoàn thành phạm vi được mô tả; chỉ đánh dấu khi có mã, kiểm thử và bằng chứng nghiệm thu tương ứng.
- **P0**: nền tảng an toàn, tính đúng đắn và khả năng vận hành; **P1**: khả năng sử dụng, SQL và tích hợp doanh nghiệp; **P2**: mở rộng quy mô và tính năng nâng cao.
- Các mã công việc ổn định (`A01`, `B01`, ...) dùng để giao việc, tạo issue và ghi kết quả; các mốc dưới đây là thứ tự đề xuất, có thể điều chỉnh sau khi đo và kiểm thử.
- Ghi commit/PR, nền tảng, lệnh test, kết quả và hạn chế vào cuối tài liệu hoặc issue liên quan. Không dùng số lượng checkbox đã hoàn thành làm bằng chứng về chất lượng production.
- Checklist giao diện và lịch sử nghiệm thu chi tiết vẫn nằm tại [studio/CHECKLIST.md](../studio/CHECKLIST.md); giao thức hiện tại tại [server/PROTOCOL.md](../server/PROTOCOL.md).

## 0. Baseline — Những gì đã có

- [x] B00.1 — SQL Engine V++ độc lập: CRUD, database, bảng, view chỉ đọc, JOIN, GROUP BY, HAVING, DISTINCT, ORDER BY, LIMIT/OFFSET, ràng buộc PK/FK/UNIQUE/NOT NULL.
- [x] B00.2 — Catalog JSON, khóa catalog, atomic rename, giao dịch batch, backup/restore; giao dịch qua nhiều request bằng bản sao catalog và optimistic conflict detection.
- [x] B00.3 — B+ tree, index đơn/đa cột, ANALYZE, EXPLAIN, thống kê tương quan, predicate pushdown, join ordering và nhiều thuật toán JOIN.
- [x] B00.4 — TCP wire protocol v1: JSON UTF-8, framing 4 byte, tối đa 1 MiB/frame, token chung, session riêng, chọn database, ping, query và transaction; tối đa 64 kết nối TCP mở, xử lý truy vấn tuần tự.
- [x] B00.5 — TLS 1.3 native thử nghiệm: Ed25519, xác minh CA/hostname phía client; listener TLS hiện phục vụ một kết nối mỗi lần.
- [x] B00.6 — VDBC native V++ với Statement/ResultSet/Metadata/Exception, SDK, Python client mẫu và JDBC adapter ban đầu; binding tham số hiện còn dựa trên SQL literal ở server.
- [x] B00.7 — Studio desktop macOS và browser: SQL editor, kết nối local/remote cơ bản, schema explorer, thiết kế bảng, sửa dữ liệu được hỗ trợ, CSV, sơ đồ quan hệ chỉ đọc, EXPLAIN và quản trị catalog local.
- [x] B00.8 — Makefile, CI/CD macOS ARM64/Linux x86-64, gói cài đặt VDB và SDK; cần nghiệm thu các nền tảng/release còn thiếu.
- [x] B00.9 — Chuyển 318 hàm hằng sang cú pháp `hằng` V++; build local Engine/Server/Studio và Studio API/state tests PASS ngày 26/11/2026.

## 1. Thứ tự triển khai và cổng nghiệm thu

| Mốc đề xuất | Nhóm công việc | Phụ thuộc | Cổng nghiệm thu |
| --- | --- | --- | --- |
| M0 — Baseline ổn định | A | Baseline | Build/test lặp lại, benchmark đối chứng, tài liệu format hiện tại |
| M1 — Storage nhị phân | B | A | Đọc/ghi theo trang, bảo toàn dữ liệu, migration JSON kiểm chứng được |
| M2 — Durability | C | B | WAL, checkpoint, crash recovery, backup/restore có kiểm chứng |
| M3 — Concurrency | D | B, C | ACID, MVCC, nhiều giao dịch đồng thời, rollback và xử lý xung đột |
| M4 — Server an toàn | E, F | A; D cho server đồng thời | RBAC, TLS, protocol tương thích, giới hạn tài nguyên, vận hành server lâu dài |
| M5 — SQL và tích hợp | G, H, I | M1–M4 cho tính năng cần engine/server | SQL đúng, driver/ORM, Studio, migration và quản trị end-to-end |
| M6 — Scale và HA | J, K | M2–M5 | Benchmark, replication, failover, PITR, phân tích và kiểm thử lỗi |
| M7 — Sản phẩm doanh nghiệp | L, M | Các năng lực tương ứng đã nghiệm thu | Gói phát hành, tài liệu/SLA, pilot, quy trình hỗ trợ và nâng cấp |

Bảo mật server cơ bản, CI, driver và Studio có thể thực hiện song song với storage khi không phụ thuộc format mới. Hoàn thành các hạng mục P0 liên quan trước khi mở server cho dữ liệu thật.

## A. P0 — Baseline, kiến trúc và công cụ phát triển

- [x] A01 — Ghi kiến trúc hiện tại: CLI, engine, catalog, server, session, protocol, VDBC/JDBC và Studio; xác định ranh giới module và các đường ghi dữ liệu.
- [ ] A02 — Chuẩn hóa build incremental; tách target khởi động Studio desktop khỏi đóng gói toàn bộ app, không build server khi Studio chỉ kết nối local/remote có sẵn; build tường minh cho release.
- [ ] A03 — Kiểm tra dependency Makefile đầy đủ, tránh nhiều build ghi cùng binary, báo tiến độ/lỗi dễ hiểu và xuất binary nguyên tử.
- [ ] A04 — Ghim V++ revision, ghi toolchain/platform và kiểm tra các primitive cần thiết: file offset, random I/O, sync/flush, atomic rename, file lock, timer, concurrency, socket/TLS, byte buffer. Bổ sung V++ primitive nếu cần trước khi dùng; ưu tiên implementation native V++.
- [ ] A05 — Thiết lập benchmark baseline trên bộ dữ liệu cố định (1K/100K/1M hàng khi khả thi), đo thời gian, throughput, p50/p95/p99, RAM, dung lượng, I/O; ghi phần cứng, cấu hình và phiên bản.
- [x] A06 — Tạo bộ kiểm thử SQL đối chứng/golden data cho NULL, kiểu số, Unicode, lỗi, constraint, rollback, JOIN và optimizer; đối chiếu với DB tham chiếu ở phần SQL tương thích.
- [ ] A07 — Chạy các bộ test hiện có và CI hai nền tảng; ghi những giới hạn chưa nghiệm thu thay vì đánh dấu PASS suy đoán.
- [x] A08 — Định nghĩa ma trận tương thích format lưu trữ, wire protocol, SDK, driver và chính sách thay đổi phá vỡ tương thích.

Nghiệm thu A: build từ checkout sạch; chạy lại không build thừa khi dependency không đổi; có báo cáo baseline và các kiểm thử hồi quy hiện hành.

## B. P0 — Binary Storage Engine, Page Storage và Buffer Pool

### B.1 — Format lưu trữ

- [x] B01 — Thiết kế format versioned: magic, byte order, page size (đề xuất thử 4 KiB/8 KiB), page ID, checksum, header và giới hạn kích thước. Ghi đặc tả trước khi chốt.
- [x] B02 — Xây dựng codec nhị phân cho INT, REAL, BOOLEAN, VARCHAR/TEXT, NULL; định nghĩa encoding, overflow và kiểm tra dữ liệu hỏng.
- [ ] B03 — Xây dựng lớp đọc/ghi file theo offset, đọc/ghi đủ byte, xử lý short I/O, hết dung lượng, file hỏng, quyền truy cập và lỗi sync.
- [ ] B04 — Quản lý page allocation/free list, page header, slotted page, record ID, record length và compaction; hỗ trợ hàng lớn/overflow pages.
- [ ] B05 — Lưu catalog/schema nhị phân với ID ổn định cho database/table/column/index, metadata ràng buộc và phiên bản format.
- [ ] B06 — Heap table: insert, scan, lookup, update, delete; quản lý free space, row relocation và reclaim page.
- [ ] B07 — Chuyển B+ tree từ cấu trúc hiện tại sang index trên page, hỗ trợ split/merge, duplicate keys, range scan, index đơn/đa cột và unique constraint.
- [ ] B08 — Giữ index, heap và metadata nhất quán khi DDL/DML thất bại; thiết kế các điểm tích hợp WAL trước khi bật ghi production.

### B.2 — Buffer Pool

- [ ] B09 — Page cache theo page ID, pin/unpin, dirty page, flush, eviction (Clock/LRU đề xuất), giới hạn RAM và thống kê hit/miss.
- [ ] B10 — Quản lý concurrent pin/latch, không evict page đang dùng; chống ghi đè/lỗi khi flush.
- [ ] B11 — Sequential scan và prefetch có giới hạn; tránh giữ toàn bảng trong RAM; hỗ trợ dataset lớn hơn buffer pool.
- [ ] B12 — Tích hợp storage API vào engine, parser/planner/command sử dụng interface thống nhất; bỏ phụ thuộc vào việc sao chép toàn catalog ở đường thực thi mới.

### B.3 — Migration và tương thích

- [ ] B13 — Công cụ chuyển JSON sang binary offline, bảo toàn schema, ID logic, kiểu dữ liệu, NULL, index, FK, view và Unicode.
- [ ] B14 — Migration sang file đích riêng, kiểm tra dung lượng, từ chối đè file tồn tại, xác minh row count/checksum logic, kiểm tra constraint và cung cấp hướng dẫn quay lại bản sao JSON.
- [ ] B15 — Nhận diện format cũ/mới, lỗi version rõ ràng; kiểm tra backup và restore từng format, không tự động sửa catalog thật khi mở.
- [ ] B16 — Kiểm thử page boundary, split/merge, free-list reuse, row lớn, file cắt cụt, checksum sai, lỗi I/O và reopen.
- [ ] B17 — Benchmark đọc/ghi/range scan 100K và 1M hàng, giới hạn RAM; so sánh với baseline JSON và xác nhận dữ liệu sau khi mở lại.

Nghiệm thu B: dữ liệu sau migration tương đương dữ liệu nguồn; table/index reopen đúng; đọc/ghi theo page và bộ nhớ bị giới hạn. Chưa nghiệm thu durability trước C.

## C. P0 — WAL, Crash Recovery và Backup

- [x] C01 — Thiết kế WAL record, LSN, transaction ID, checksum, segment và version; định nghĩa redo/undo hoặc cơ chế recovery tương đương.
- [ ] C02 — WAL append, sync và quy tắc log-before-data; xác định rõ thời điểm COMMIT được xác nhận cho từng chế độ durability.
- [ ] C03 — Ghi log cho row/index/catalog thay đổi, page allocation và DDL; hỗ trợ rollback và bảo toàn atomicity toàn giao dịch.
- [ ] C04 — Checkpoint, dirty-page tracking, WAL rotation và retention; không xóa WAL còn cần để phục hồi.
- [ ] C05 — Startup recovery: phát hiện shutdown bất thường, replay giao dịch committed, loại bỏ uncommitted, xử lý torn/truncated log, checksum mismatch và recovery lặp lại an toàn.
- [ ] C06 — Fault injection tại các điểm ghi log, flush, checkpoint, commit, page write, metadata update và disk-full; kiểm tra kill/restart và lỗi I/O.
- [ ] C07 — Backup nhất quán online/offline, manifest, checksum, format version, backup đầy đủ và kiểm tra restore độc lập.
- [ ] C08 — WAL archiving và backup incremental; nền tảng point-in-time recovery, retention và xác minh log chain.
- [ ] C09 — Công cụ integrity check, phát hiện lỗi page/index/catalog và hướng dẫn phục hồi từ backup; không sửa dữ liệu im lặng.
- [ ] C10 — Đo RPO/RTO, write latency và WAL overhead; thiết lập mục tiêu theo workload pilot và công bố cấu hình đo.

Nghiệm thu C: sau lỗi mô phỏng và khởi động lại, mọi commit đã được xác nhận ở chế độ durable phải còn tồn tại, mọi thay đổi chưa commit phải được loại bỏ; backup khôi phục thành catalog nhất quán.

## D. P0 — MVCC, ACID và Concurrent Transactions

- [ ] D01 — Định nghĩa transaction state, transaction ID, snapshot visibility và vòng đời phiên; chọn isolation mặc định, mô tả semantics cho từng mức hỗ trợ.
- [ ] D02 — MVCC row versions, visibility rules, commit/abort metadata; xử lý update/delete, đọc dữ liệu đã commit và đọc thay đổi của chính giao dịch.
- [ ] D03 — Lock/latch cho metadata, row/index và DDL; thiết kế lock ordering, timeout, deadlock detection và retry.
- [ ] D04 — Kiểm tra xung đột write/write, unique/FK giữa các giao dịch, phantom và write skew theo isolation đã công bố.
- [ ] D05 — COMMIT/ROLLBACK nhiều request dựa trên transaction thực trong engine; thay thế stage toàn catalog theo lộ trình tương thích.
- [ ] D06 — Autocommit, savepoint, rollback to savepoint và transaction timeout; cleanup khi client disconnect hoặc crash.
- [ ] D07 — Garbage collection/vacuum version cũ, quản lý oldest snapshot, reclaim page và index entry.
- [ ] D08 — Chạy nhiều session đọc/ghi đồng thời, scheduler/worker và giới hạn memory/CPU; tránh giữ global lock xuyên truy vấn.
- [ ] D09 — Kiểm thử concurrency deterministic, lost update, dirty/non-repeatable read, phantom, deadlock, crash khi commit và consistency của index/FK.
- [ ] D10 — Stress test nhiều client, giao dịch dài/ngắn, workload đọc/ghi trộn; đo throughput, tail latency và lock waits.

Nghiệm thu D: kết quả đúng theo isolation đã công bố, giao dịch đồng thời không làm hỏng dữ liệu, không rò rỉ lock/session khi lỗi, recovery C vẫn PASS.

## E. P0/P1 — VDB Server, xác thực và phân quyền

### E.1 — Bảo mật (P0)

- [ ] E01 — Thêm địa chỉ bind tường minh, mặc định loopback cho dev; chỉ mở interface khác theo cấu hình; chính sách TLS và insecure mode rõ ràng.
- [ ] E02 — Kiểm toán và kiểm thử TLS native, xác minh certificate/key/hostname, certificate rotation, timeout handshake, interoperability; hỗ trợ nhiều kết nối TLS trước production.
- [ ] E03 — System catalog người dùng, role và quyền; tạo tài khoản admin bootstrap an toàn, vô hiệu hóa tài khoản, đổi mật khẩu.
- [ ] E04 — Xác thực từng người dùng, password hashing có salt bằng KDF chuẩn đã được kiểm chứng (ví dụ Argon2id); nếu primitive chưa có, bổ sung dependency an toàn hoặc triển khai và kiểm thử phù hợp, không lưu plaintext.
- [ ] E05 — `CREATE/ALTER/DROP USER`, `CREATE/DROP ROLE`, `GRANT`, `REVOKE`; kiểm tra quyền trên database, schema, table, view và thao tác SQL.
- [ ] E06 — Áp dụng authorization tại engine/server cho mọi request, metadata, backup/restore, routine, prepared statement và transaction; deny-by-default cho quyền chưa cấp.
- [ ] E07 — Session authentication, token expiry/revocation nếu hỗ trợ token, rate limit đăng nhập, ngăn lộ secret qua log và lưu cấu hình an toàn.
- [ ] E08 — Kiểm thử phân quyền chéo user/database, quyền bị thu hồi, token sai, SQL injection, malformed request, thao tác admin và TLS negative cases.

### E.2 — Runtime server (P1; phần an toàn tài nguyên là P0)

- [ ] E09 — Tích hợp engine lâu dài trong tiến trình server thay cho gọi CLI mỗi query; quản lý catalog handle và transaction context.
- [ ] E10 — Connection lifecycle, session registry, worker pool, giới hạn kết nối, backpressure và shutdown graceful; xác định giới hạn TCP/TLS riêng.
- [ ] E11 — Connection pooling ở driver/ứng dụng, reuse session an toàn, reset autocommit/database/transaction và health check; cân nhắc server-side pool/proxy khi có nhu cầu.
- [ ] E12 — Deadline query tổng thể, cancel request, xử lý query bị ngắt và rollback/cleanup.
- [ ] E13 — Quota RAM, CPU/time, số kết nối, kích thước request/result, temp disk và giới hạn theo user/role.
- [ ] E14 — Audit log có actor, timestamp, object, action, result và request ID; che dữ liệu/secret nhạy cảm, retention và quyền xem log.
- [ ] E15 — Slow query log, metrics về connection/transaction/lock/cache/I/O/WAL, health/readiness và thông báo lỗi vận hành.
- [ ] E16 — Cấu hình server versioned, kiểm tra cấu hình, signal handling, service manager, log rotation; tài liệu deploy local/on-premise.
- [ ] E17 — Load test, soak test, ngắt mạng, reconnect, timeout, shutdown, TLS nhiều phiên và kiểm tra truy cập chéo session.

Nghiệm thu E: hai tài khoản có quyền khác nhau qua TLS được kiểm tra ở server; truy cập trái quyền thất bại kể cả gọi protocol trực tiếp; server chịu tải và cleanup đúng theo ngưỡng đã công bố.

## F. P1 — Wire Protocol và Prepared Statement thực sự

- [ ] F01 — Đặc tả capability negotiation, versioning và quy tắc fallback; giữ client v1 hoạt động với feature set cũ trong giai đoạn chuyển tiếp.
- [ ] F02 — Parse/bind placeholder `?` thành AST/plan có tham số kiểu hóa; tránh nối literal SQL trên đường thực thi mới.
- [ ] F03 — `prepare`, `bind`/`execute`, `close statement`, handle theo session; kiểm tra quyền lại khi thực thi và invalidate plan khi schema đổi.
- [ ] F04 — Batch execute, generated keys, typed metadata, error code/SQLSTATE thống nhất; hỗ trợ NULL/decimal/Unicode và giới hạn số tham số.
- [ ] F05 — Cursor/fetch theo batch, streaming kết quả, close cursor, cancellation và backpressure; giải phóng tài nguyên khi disconnect.
- [ ] F06 — Protocol fuzzing cho frame phân mảnh/gộp, JSON sai, kích thước vượt ngưỡng, timeout, request ID, reconnect và khả năng tương thích client/server.
- [ ] F07 — Contract tests dùng chung VDBC/JDBC/Python; cập nhật đặc tả wire và ma trận capability.

Nghiệm thu F: một statement chuẩn bị thực thi nhiều lần với tham số khác nhau; xử lý đúng chuỗi chứa dấu nháy, NULL, typed metadata và quyền; fetch kết quả lớn không vượt giới hạn bộ nhớ; client v1 không bị phá vỡ ngoài chính sách đã công bố.

## G. P1 — Mở rộng SQL và Query Engine

- [ ] G01 — Kiểu dữ liệu DECIMAL/NUMERIC chính xác, DATE/TIME/TIMESTAMP, BLOB; quy tắc conversion, precision, timezone, collation và NULL.
- [ ] G02 — Scalar expression/function, toán học, string/date, CASE, CAST, COALESCE; quy tắc type checking và overflow.
- [ ] G03 — DEFAULT, CHECK, sequence, identity/auto-increment, generated keys và generated columns; semantics khi rollback/concurrent insert.
- [ ] G04 — Subquery scalar/IN/EXISTS, correlated subquery; UNION/UNION ALL, INTERSECT, EXCEPT và CTE (recursive CTE sau khi CTE cơ bản ổn định).
- [ ] G05 — Window function: OVER, PARTITION BY, ORDER BY, frame, ROW_NUMBER, RANK, SUM/AVG.
- [ ] G06 — Mở rộng DML: INSERT ... SELECT, UPSERT theo cú pháp được chọn, bulk insert, RETURNING và ALTER TABLE an toàn.
- [ ] G07 — Stored procedure và function: tham số, kiểu trả về, scope, transaction/error semantics và giới hạn tài nguyên; thiết kế tích hợp V++ theo quyền hạn rõ ràng.
- [ ] G08 — Trigger BEFORE/AFTER, INSERT/UPDATE/DELETE, row/statement semantics, tránh recursion vô hạn và rollback nhất quán.
- [ ] G09 — Range index scan, covering/index-only scan nếu metadata visibility cho phép; bổ sung cost model, histogram/statistics và plan invalidation.
- [ ] G10 — EXPLAIN ANALYZE có số đo thật theo toán tử, actual vs estimated rows, thời gian, I/O, cache; ghi rõ câu truy vấn có thực thi và tác động ghi.
- [ ] G11 — Parallel scan/JOIN/aggregate khi có snapshot, worker và resource quota; spill sort/hash ra disk với cleanup khi lỗi.
- [ ] G12 — Kiểm thử SQL theo từng feature, so sánh optimizer bật/tắt trên dữ liệu giống nhau và benchmark query plan.

Nghiệm thu G: mỗi nhóm cú pháp có đặc tả, parser/binder/planner/execution, test kết quả và lỗi; cập nhật khả năng hỗ trợ trong driver metadata và Studio help.

## H. P1 — VDBC, JDBC, ODBC và ORM

- [ ] H01 — Nâng cấp VDBC native: server-side prepared statements, autocommit, typed values, streaming, cancellation, timeout, pool, metadata index/FK/view/type và SQLSTATE.
- [ ] H02 — Ổn định API VDBC, SDK versioned, tài liệu tiếng Việt/Anh, ví dụ CRUD/transaction, phát hành và kiểm thử cài SDK độc lập.
- [ ] H03 — Hoàn thiện JDBC adapter hiện có: typed ResultSet, generated keys, batch, metadata, savepoints, autocommit, isolation, streaming và TLS; kiểm thử Java 17/21, DBeaver, Spring JDBC và HikariCP.
- [ ] H04 — Hibernate Dialect, mapping kiểu/DDL/pagination/sequence, schema validation, Spring Data JPA CRUD/quan hệ/transaction; kiểm thử migration qua Flyway/Liquibase ở mức hỗ trợ thực tế.
- [ ] H05 — Python DB-API 2.0, package, typed exceptions, cursor, context manager, pool tương thích; kiểm thử FastAPI, SQLAlchemy và Django backend theo nhu cầu.
- [ ] H06 — C ABI versioned cho C/C++, ownership, memory allocation/free, thread safety và error model.
- [ ] H07 — ODBC driver/DSN, metadata, binding, transaction và TLS; kiểm thử ODBC client, Excel/Power BI trên nền tảng được công bố.
- [ ] H08 — Node.js/TypeScript async driver, npm, cancellation và pool; kiểm thử NestJS.
- [ ] H09 — .NET ADO.NET provider, NuGet và tích hợp ASP.NET; Go database/sql driver và Rust crate theo nhu cầu.
- [ ] H10 — CI contract tests cho tất cả driver đã công bố; compatibility matrix, negative cases, tài liệu nâng cấp và lifecycle support.

Nghiệm thu H: ứng dụng độc lập qua VDBC/JDBC/ODBC và driver đã chọn thực hiện CRUD có tham số, metadata, commit/rollback, lỗi quyền và TLS; unsupported feature phải báo lỗi rõ ràng.

## I. P1 — VDB Studio và công cụ quản trị

- [ ] I01 — Hoàn thiện hồ sơ remote (host/port/database, tài khoản, TLS CA, test connection, timeout, reconnect, quản lý secret an toàn) và cách ly trạng thái từng kết nối.
- [ ] I02 — Chuẩn hóa tiếng Việt giao diện, tooltip tất cả icon/button, loại bỏ thao tác trùng; trạng thái disabled có lý do, keyboard navigation và accessibility.
- [ ] I03 — Query Editor bất đồng bộ, cancel, timeout, progress, session/transaction controls, autocommit và trạng thái commit/rollback thật.
- [ ] I04 — ER Diagram: nâng cấp sơ đồ chỉ đọc hiện có, bố cục/kéo thả, zoom, quan hệ nhiều cột, export và thiết kế schema có SQL preview/validation.
- [ ] I05 — Visual Query Builder: chọn bảng/cột, JOIN, filter, sort, group, aggregate, preview SQL và chạy qua engine.
- [ ] I06 — Data Import Wizard: mở rộng CSV hiện có, Excel/JSON, mapping kiểu/cột, preview, NULL, Unicode, bulk import, báo lỗi theo hàng và rollback theo chính sách chọn.
- [ ] I07 — Export CSV/JSON/Excel/SQL dump có streaming, schema/data tùy chọn, encoding và bảo vệ dữ liệu nhạy cảm.
- [ ] I08 — Schema Comparison: diff table/column/index/constraint/view, tạo migration SQL, preview và thực thi có transaction khi hỗ trợ.
- [ ] I09 — Data Comparison: so sánh theo PK/khóa được chọn, checksum theo lô, báo khác biệt và tùy chọn đồng bộ có xác nhận.
- [ ] I10 — Visual EXPLAIN: cây toán tử, estimated/actual rows, cost, thời gian, I/O, bottleneck; liên kết EXPLAIN ANALYZE với cảnh báo thao tác ghi.
- [ ] I11 — Query Profiler: timeline, CPU/I/O/lock/cache, slow query, lịch sử và so sánh lần chạy.
- [ ] I12 — Server Dashboard: CPU/RAM/disk, throughput, connection/session/transaction, lock, WAL, cache, uptime, health và biểu đồ theo thời gian.
- [ ] I13 — User Management: user/role/privilege, tạo/đổi/thu hồi quyền và audit; mọi thao tác dùng API server thật.
- [ ] I14 — Backup Scheduler: lập lịch, retention, kiểm tra kết quả, thông báo lỗi, danh sách backup, restore preview và drill phục hồi.
- [ ] I15 — AI SQL Assistant: schema-aware SQL generation, giải thích/tối ưu SQL, provider local hoặc cấu hình rõ; chỉ gửi dữ liệu theo quyền cho phép, preview SQL và xác nhận thao tác thay đổi dữ liệu.
- [ ] I16 — Nghiệm thu UI desktop macOS và browser Linux, lỗi mạng, khóa session, database lớn, tab độc lập, dialog, tooltip và phím tắt.

Nghiệm thu I: mỗi tính năng UI gọi chức năng thật và phản ánh capability server; kiểm thử local/remote, lỗi, rollback và quyền hạn, không hiển thị thành công giả.

## J. P2 — Storage/Query nâng cao

- [ ] J01 — Table partitioning theo range/list/hash, partition pruning, insert routing, constraint, detach/attach và maintenance.
- [ ] J02 — Full-text Search: tokenizer Unicode, hỗ trợ tiếng Việt và lựa chọn chuẩn hóa dấu; inverted index, ranking, update/delete và transaction consistency.
- [ ] J03 — Vector Search: kiểu vector, dimension/type validation, exact nearest neighbor, distance cosine/L2/dot product; benchmark chất lượng/tốc độ.
- [ ] J04 — Index vector ANN (chọn HNSW/IVF sau benchmark), recall@k, bộ nhớ, persistence, rebuild, delete/update, concurrency và lọc metadata.
- [ ] J05 — Materialized View: tạo, lưu kết quả, refresh toàn phần/gián tiếp hoặc incremental khi hỗ trợ, dependency tracking và consistency.
- [ ] J06 — Compression, query memory budgeting, temp-file spill, statistics nâng cao và workload analytics; ưu tiên theo số đo thực tế.

Nghiệm thu J: tính đúng đắn, recovery/transaction tương thích, benchmark dataset thực tế và giới hạn RAM/disk được công bố; không cam kết mức hiệu năng chưa đo.

## K. P2 — Replication, HA, VDB Cluster và PITR

- [ ] K01 — Replication vật lý dựa trên WAL/LSN; primary/replica, snapshot bootstrap, streaming, reconnect, lag và kiểm tra log chain.
- [ ] K02 — Read replica, snapshot consistency, read-after-write policy, routing và xử lý replica tụt hậu.
- [ ] K03 — Định nghĩa replication sync/async, ACK/durability, RPO/RTO và hành vi khi mất quorum hoặc partition mạng.
- [ ] K04 — Failover có fencing, term/epoch và cơ chế đồng thuận đã kiểm chứng; ngăn split-brain, tránh promote replica chưa đủ dữ liệu ngoài chính sách đã chọn.
- [ ] K05 — Failback, rejoin, resync và rolling upgrade; kiểm tra node mất kết nối, disk lỗi, primary crash và khôi phục.
- [ ] K06 — PITR: restore full backup + WAL đến LSN/thời điểm giao dịch được chọn, kiểm chứng dữ liệu và thao tác sau điểm phục hồi bị loại bỏ.
- [ ] K07 — VDB Cluster: topology, membership, shard/partition routing; thiết kế distributed transaction và consistency trước khi hỗ trợ ghi qua nhiều shard.
- [ ] K08 — Load/fault injection nhiều node, network partition, failover, replication lag, backup/restore và chaos test trong môi trường test.

Nghiệm thu K: không có hai primary ghi đồng thời ngoài mô hình consistency công bố; kiểm tra mất node/đường truyền và phục hồi, đo RPO/RTO với workload cố định.

## L. P1/P2 — Sản phẩm bổ trợ và tích hợp doanh nghiệp

| Sản phẩm | Phụ thuộc chính | Ưu tiên |
| --- | --- | --- |
| VDB Migration | B, G, H | P1 |
| VDB Monitor | E, I | P1 |
| VDB Firewall | E, F | P1/P2 |
| VDB Sync | C, D, F | P2 |
| VDB Analytics | G, J | P2 |
| VDB Cluster | K | P2 |
| VDB Cloud | E, K, L, M | P2 |
| VDB Enterprise | M và các gate phù hợp | P1/P2 |

### L.1 — VDB Migration

- [ ] L01 — Adapter đọc schema/data từ MySQL, PostgreSQL; bổ sung SQL Server/Oracle theo nhu cầu và quyền truy cập được cấp.
- [ ] L02 — Mapping kiểu, constraint, identity/sequence, index, view, function; báo feature không tương thích trước migration.
- [ ] L03 — Bulk copy, checkpoint/resume, retry idempotent, error report, row count/checksum/constraint validation.
- [ ] L04 — Dry-run, kế hoạch downtime/cutover, rollback và migration rehearsal trên bản sao; đánh giá truy vấn ứng dụng sau chuyển đổi.

### L.2 — VDB Monitor và VDB Firewall

- [ ] L05 — Agent/exporter metrics, dashboards, cảnh báo tài nguyên, lock, slow query, replication lag, backup và health; tích hợp hệ giám sát chuẩn qua API phù hợp.
- [ ] L06 — Audit collection, log retention, redaction và phân quyền xem dữ liệu; cảnh báo sự cố có thông tin đủ để điều tra.
- [ ] L07 — Firewall query policy theo AST, user/role/object, allow/deny, quota, giới hạn truy vấn rủi ro; chạy chế độ quan sát trước enforcement.
- [ ] L08 — Policy versioning, audit quyết định, exception được kiểm soát, kiểm thử false positive, bypass và fail-open/fail-closed theo cấu hình công bố.

### L.3 — VDB Sync và VDB Analytics

- [ ] L09 — Change Data Capture (CDC) từ log committed, cursor/offset, snapshot initial load, ordering, replay/idempotency và schema evolution.
- [ ] L10 — Đồng bộ một chiều, retry/reconnect, checkpoint, xác minh checksum và cảnh báo lag; đồng bộ hai chiều chỉ sau khi có quy tắc conflict resolution.
- [ ] L11 — API/connector đồng bộ với hệ thống khác, TLS, least privilege, secret management và giới hạn tải.
- [ ] L12 — Analytics: aggregation lớn, batch/vectorized execution hoặc columnar storage sau benchmark; dashboard/BI qua driver, workload isolation và resource quota.

### L.4 — VDB Cloud

- [ ] L13 — Control plane quản lý instance/project/tenant, provision, resize, suspend và delete có kiểm soát; tách control plane/data plane.
- [ ] L14 — Cách ly tenant, network, identity/RBAC, encryption at rest/in transit, key management, backup/PITR và audit.
- [ ] L15 — Quản lý lifecycle, health, monitoring, HA, rolling upgrade, quota và resource scheduling.
- [ ] L16 — Usage metering, billing, limits, cost model, export dữ liệu và quy trình hỗ trợ; thử nghiệm pilot on-premise/private cloud trước mở rộng public cloud.

Nghiệm thu L: từng sản phẩm có phạm vi/API độc lập, test tích hợp VDB thật, failure/retry/permission tests và tài liệu cài đặt; đo được giá trị sử dụng ở pilot.

## M. P0/P1/P2 — Distribution, VDB Enterprise và thương mại hóa

### M.1 — Phát hành và chất lượng (P0/P1)

- [ ] M01 — CI sạch trên macOS ARM64 và Linux x86-64 với V++ revision ghim; kiểm thử Windows native và kiến trúc khác khi toolchain hỗ trợ.
- [ ] M02 — Mở rộng CI: SQL, storage, recovery, concurrency, security, protocol, driver, Studio, benchmark smoke và package install/update; tránh phát hành khi gate bắt buộc FAIL.
- [ ] M03 — Đóng gói Engine, Server, Studio, VDBC SDK, JDBC/ODBC và các adapter đã nghiệm thu; checksum, SBOM, giấy phép, dependency inventory, ký release.
- [ ] M04 — Installer/uninstaller/update/rollback bảo toàn dữ liệu, kiểm tra format compatibility, backup trước nâng cấp, upgrade rehearsal; macOS Developer ID/notarization khi có điều kiện.
- [ ] M05 — Quy trình báo cáo lỗ hổng, dependency audit, triage, vá và security advisory; đánh giá bảo mật độc lập trước cam kết production.
- [ ] M06 — Tài liệu SQL, API, protocol, deployment, migration, backup/recovery, tuning, bảo mật, hạn chế và compatibility matrix bằng tiếng Việt/Anh.

### M.2 — VDB Enterprise và pilot (P1/P2)

- [ ] M07 — Xác định edition/community/enterprise theo tính năng và điều khoản giấy phép; kiểm tra quyền sử dụng/phân phối dependency, nhãn hiệu và license tương ứng trước phát hành thương mại.
- [ ] M08 — Chọn workload pilot thực tế (ví dụ kho, ERP hoặc dịch vụ nội bộ), yêu cầu dữ liệu, tải, bảo mật, downtime, backup và RPO/RTO; đo baseline của hệ thống đang dùng.
- [ ] M09 — Bộ cài on-premise, cấu hình khuyến nghị, hardening, backup schedule, runbook vận hành, disaster recovery và kiểm thử upgrade.
- [ ] M10 — Pilot trên dữ liệu thử nghiệm/bản sao được phép, đối chiếu correctness, benchmark, chi phí vận hành/giấy phép và công sức migration; ghi vấn đề chưa đạt.
- [ ] M11 — Nghiệm thu với đơn vị pilot, đào tạo quản trị viên, quy trình support/ticket, escalation và cam kết SLA dựa trên năng lực đã đo.
- [ ] M12 — Xây dựng dịch vụ hỗ trợ/bảo trì, gói triển khai và mô hình giá; lập kế hoạch LTS, version policy và vòng đời sản phẩm.
- [ ] M13 — Chỉ công bố production-ready cho phạm vi đã đạt các gate P0 liên quan, recovery/security/load/upgrade test và nghiệm thu pilot; duy trì danh sách tính năng thử nghiệm riêng.

Nghiệm thu M: release cài đặt được từ artifact sạch, nâng cấp/rollback có kiểm chứng, tài liệu và quy trình hỗ trợ đủ cho workload đã nghiệm thu. Không mở rộng cam kết sang workload chưa kiểm thử.

## Quy tắc hoàn thành từng công việc

- [ ] Q01 — Mô tả feature, phụ thuộc, API/format/semantics, giới hạn và tiêu chí nghiệm thu trước khi thực hiện.
- [ ] Q02 — Kiểm thử đơn vị, integration, hồi quy và negative case theo rủi ro; với storage/server có thêm crash/concurrency/security tests liên quan.
- [ ] Q03 — Build bằng V++ revision đã ghim; test trên các nền tảng được hỗ trợ; lưu lệnh/kết quả thực tế, không dựa vào artifact cũ.
- [ ] Q04 — Tài liệu/API/help và compatibility được cập nhật; kiểm tra migration/rollback nếu thay đổi format hoặc protocol.
- [ ] Q05 — Đo benchmark khi ảnh hưởng hiệu năng; ghi dữ liệu thử, cấu hình, số đo và so sánh baseline.
- [ ] Q06 — Review diff, ghi commit/PR và kết quả nghiệm thu; đánh dấu checkbox tương ứng sau khi đủ bằng chứng.

## Nhật ký thực hiện

| Ngày | Mã công việc | Commit/PR | Kiểm thử / bằng chứng | Trạng thái / hạn chế |
| --- | --- | --- | --- | --- |
| 26/11/2026 | B00.9 | Local Developer | Build Engine/Server/Studio; 318 hằng; Studio state/API PASS | Chưa xác minh CI GitHub |

| 26/11/2026 | A01, A06, A08 | Local Developer | ARCHITECTURE.md, COMPATIBILITY.md; `python3 tests/sql_reference.py` PASS (SQLite), `build/roadmap-regression.log` | Hoàn thành phạm vi tài liệu và đối chứng local; chưa xác minh CI pin |
| 26/11/2026 | A02, A03 | Local Developer | Build Engine/Studio/Server; `make test-build` PASS (cùng target, incremental và lỗi compiler) | Đã tách studio-desktop; còn kiểm tra clean checkout, dependency/toolchain và macOS bundle |
| 26/11/2026 | A04, A07 | Local Developer | TOOLCHAIN.md; `tests/test.sh`, `tests/sql_reference.py`, `tests/studio_state.js` PASS; CI thêm storage/reference/build | V++ local 0a71d50d khác pin 8280b39a; chưa chạy CI hai nền tảng, thiếu random-write/sync/bind |
| 26/11/2026 | A05 | Local Developer | `build/roadmap-baseline.json`: 1K, 10 mẫu/workload, macOS ARM64 M3 Pro 36 GiB | Baseline JSON 22.006 byte; load 3,518 s; p50 count 380,73 ms; point 378,66 ms; range 399,21 ms; update 1455,07 ms. Chưa đo 100K/1M, có build song song, I/O counter 0 không phản ánh đĩa vật lý |
| 26/11/2026 | B01, B02, B03, B04, B16 | Local Developer | STORAGE_FORMAT.md; `make test-storage` PASS (`build/roadmap-storage-final.log`), scalar golden bytes, CRC32, slot reuse, stale RID, compaction, offset reader, lỗi checksum/EOF | B01/B02 hoàn thành phạm vi codec thử nghiệm trên local; B03/B04/B16 còn random-write, free-list, overflow tích hợp, fault I/O và pin |
| 26/11/2026 | E07 | Local Developer | vdb không in token cấu hình; `python3 tests/server_protocol.py --offline` PASS | Còn kiểm thử log TCP/TLS, expiry/revocation và rate limit |
| 26/11/2026 | B03, B04, B06, B16 | Local Developer | `make test-storage` PASS (`build/roadmap-storage-freelist.log`); row codec theo schema, update/scan slotted page, inline/overflow envelope, đọc lại hàng lớn, free-page codec, kiểm tra cycle free-list/overflow và file cắt cụt | Reader snapshot thử nghiệm; chưa có cấp phát/tái sử dụng page, random-write, heap table đầy đủ, WAL và nghiệm thu theo pin |
| 26/11/2026 | B09, B16 | Local Developer | `make test-storage` PASS (`build/roadmap-storage-cache.log`); LRU 2 page với 2 hit/4 miss/2 eviction, cách ly byte caller, giới hạn capacity và từ chối đọc sau close; `python3 tests/check_constants.py` (369 hằng) và `python3 tests/build_native.py` PASS | Cache đọc snapshot bất biến, tối đa 1024 page; chưa có pin/unpin, dirty flush, latch, RAM benchmark hoặc CI theo pin |
| 26/11/2026 | B03, B04, B06, B11, B16 | Local Developer | `make -j3 test-storage` PASS (`build/roadmap-storage-heap.log`); heap staging nhiều page, RID lookup và scan sau reopen với cache 1, overflow Unicode 8 KB, hàng rỗng/NULL, từ chối row sai, file chưa finish và backward link | Snapshot một bảng, schema ngoài file; chưa có catalog nhị phân, random-write, update/delete trên file, WAL, fsync, prefetch và benchmark dataset lớn |
| 26/11/2026 | B05, B16 | Local Developer | `make -j3 test-storage` PASS (`build/roadmap-storage-metadata.log`); codec metadata version 1, object/parent ID, map/list/scalar lồng, encode ổn định, Unicode, từ chối parent sai, key trùng, dữ liệu cắt cụt, byte dư và nesting vượt giới hạn; constants PASS (376 hằng) | Chưa cấp ID bền vững, kiểm tra quan hệ giữa object, lưu catalog nhiều bảng vào page, migration hoặc CI theo pin |

| 26/11/2026 | B05, B06, B11, B13, B14, B16 | Local Developer | `make -j3 test-storage build/vdb-migrate-binary` PASS (`build/roadmap-storage-snapshot.log`); `python3 tests/storage_migration.py` PASS (`build/roadmap-migration-integration.log`): 2 database, 4 bảng, 5 row, 20 metadata object, 9 page; CRC từng page bằng Python zlib, Unicode overflow, NULL/REAL/BOOLEAN, FK, composite unique index, view lồng, bảng rỗng, kết quả nhị phân ổn định, JSON nguồn giữ nguyên, từ chối đè file/lock/JSON lỗi/FK sai | Migration offline thử nghiệm; index lưu định nghĩa, chưa restore binary, chưa kiểm tra reachability toàn file, chưa có ID allocator DDL, fsync/WAL và CI theo pin |

| 26/11/2026 | B15 | Local Developer | `sh -n vdb`; `python3 tests/storage_migration.py` PASS (`build/roadmap-migration-format.log`); SQL/backup/restore từ chối binary v1.0 và version không hỗ trợ, giữ nguyên nguồn, không tạo đích; `python3 tests/sql_reference.py` PASS | Nhận diện tại CLI; chưa triển khai binary backup/restore, direct engine và kiểm tra CI hai nền tảng |

| 26/11/2026 | B05, B06, B11, B13, B14, B15, B16 | Local Developer | `make -j3 test-storage build/vdb-migrate-binary` PASS (`build/roadmap-storage-restore.log`); `make all` PASS; `python3 tests/storage_migration.py` PASS (`build/roadmap-storage-restore-integration.log`): phục hồi JSON, dựng lại index, đối chiếu SQL, roundtrip nhị phân, phát hiện page sai extent, CRC, overflow, LSN và page mồ côi | Restore offline thử nghiệm; chưa có SQL trực tiếp trên binary, object ID bền vững hoặc CI theo pin |
| 26/11/2026 | B15, C07, C09 | Local Developer | `python3 tests/storage_migration.py` PASS (`build/roadmap-snapshot-integrity.log`): `--verify`, `--copy`/`--backup`, SHA-256, phục hồi bản sao, từ chối file lỗi, lock và đè đích | Snapshot offline bất biến, chưa có manifest, fsync, online backup hoặc integrity cho index lưu trên page |

| 26/11/2026 | B07, B16 | Local Developer | `make -j3 test-storage` PASS (`build/roadmap-index-regression-final.log`), 381 hằng PASS; codec internal/leaf, composite key, duplicate/unique, RID, prefix bound, CRC, reopen và cách ly snapshot heap/catalog | Chưa có cây nhiều page tự xây, range scan xuyên page, split/merge hay tích hợp SQL |

| 26/11/2026 | B07, B16, C09 | Local Developer | `make -j3 test-storage` PASS (`build/roadmap-index-tree.log`): cây B+ tree 3 tầng, 7 data/index page, duplicate qua leaf, range inclusive/exclusive, unique, root rỗng, phát hiện separator sai và leaf link sai | File index offline độc lập; chưa có split/merge động, heap/catalog integration, streaming range và RID validation |
| 26/11/2026 | C01, B08 | Local Developer | `docs/WAL_FORMAT.md`: segment/record v1, LSN/txid u64, CRC, redo-only/no-steal, commit sync, checkpoint/retention, recovery và điểm tích hợp DDL/DML | C01 hoàn thành phạm vi thiết kế; C02–C06 chưa triển khai, cần primitive sync/random-write và storage mutable |

| 26/11/2026 | B08, C02–C06 | Local Developer | `make -j3 test-storage` PASS (`build/roadmap-wal-regression.log`), 396 hằng PASS; WAL codec native, golden CRC Python zlib, LSN u64 chính xác, superblock mutable v2/UUID, page image, commit xuyên segment, abort, transaction dở dang, duplicate page, allocation thiếu, LSN gap, CRC và torn tail | Validator trong RAM, chưa append/sync, manifest, random-write, replay thực tế, fault injection hoặc CI pin; engine vẫn JSON. C02–C06 giữ nguyên chưa hoàn thành. |

| 26/11/2026 | A04, C03–C06 | Local Developer | `make -j3 test-storage` PASS (`build/roadmap-wal-manifest-regression.log`); manifest checkpoint v1.0 80 byte, golden CRC Python zlib, record boundary/UUID/LSN/page count, bỏ qua giao dịch trước checkpoint, kiểm tra commit ở segment kế tiếp, offset sai và reserved byte; 398 hằng PASS | Codec/validator trong RAM; V++ local vẫn thiếu read/write không truncate và sync file/directory; short I/O/EINTR có xử lý trong source nhưng chưa fault-test. Chưa có publish manifest, replay data file, streaming WAL hay CI theo pin. |

| 26/11/2026 | A04, B03, B16, C02, C05, C06 | Local Developer | V++ `3d97a734cc315a42d1e3f96a74009aeac163bf21`: tái tạo runtime, native file seek PASS; raw offset read/write, fsync/dirsync, reopen PASS; `python3 tests/storage_io_fault.py` PASS (partial write/EFBIG, ENOENT, EACCES và giữ nguyên file); `make -j3 test-storage` PASS (`build/roadmap-storage-streaming-regression.log`); WAL streaming max 4136 byte/read, validation-only, short read, hai lượt không replay nếu segment sau lỗi, redo file với extent dở dang và allocation đảo thứ tự, reopen và lặp lại PASS (`build/roadmap-wal-redo.log`); 409 hằng và build publication PASS; target `test-storage-io-raw` PASS (`build/roadmap-storage-io-raw-gate.log`) | Target đầy đủ `test-storage-io` FAIL (`build/roadmap-storage-io-full-gate.log`): writer lock opcode 229 lỗi 22; hardlink opcode 220 trả -1, segment publish thất bại. Giữ pin cũ, chưa nghiệm thu clean bootstrap/CI Linux, fault ENOSPC/EINTR/fsync, allocator/DDL transaction, ACK, rotation, truncate, retention, checkpoint publication, crash-kill, full integrity hoặc startup recovery. Replay thử nghiệm trên file fixture dưới điều kiện độc quyền. A04/B03/B16/C02/C05/C06 tiếp tục mở. |

| 26/11/2026 | A04, B03, B08, B16, C02–C06 | Local Developer | V++ `b046ae38bd8fd95c29e593cc83caea48aa6a8a1e` có trên remote; tái tạo runtime và build vpp-cli; fixture `native_file_seek.vi` PASS (`build/roadmap-vpp-b046ae3-seek.log`); `make test-storage-io` PASS (`build/roadmap-storage-io-b046ae3.log`): đủ 5 primitive, khóa đa tiến trình và release sau kill, hardlink no-clobber, commit preflight, WAL sync trước data, page 0 cuối, sync data trước trả LSN, reopen/replay, partial WAL write/EFBIG giữ nguyên data; 409 hằng và build publication PASS. Cập nhật pin và đưa full I/O gate vào `test-storage`/CI. | Local macOS ARM64 với prebuilt i32, CI và clean bootstrap chưa xác nhận. API commit thử nghiệm một batch/segment mới; caller giữ khóa và chain đã recovery. Chưa có allocator, heap/index/catalog transaction, SQL ACK, checkpoint/rotation/retention, startup, ENOSPC/fsync failure và crash-kill toàn pipeline. Các mục vẫn mở đến khi đạt nghiệm thu. |

| 26/11/2026 | A04, B04, B08, B16, C02–C03 | Local Developer | Full V++ CMake build b046ae3 hoàn tất vpp-cli/vpp-vm/vpp-tools/vpp-jit; `make -j3 test-storage` PASS (`build/roadmap-storage-b046ae3-regression.log`); fixture native private page transaction PASS (`build/roadmap-page-transaction.log`), allocation/reclaim, read-your-own-writes, quota, rollback byte-for-byte, WAL commit/reopen và free-list cycle. | Build dùng prebuilt i32, chưa nghiệm thu CI hai nền tảng. Heap/catalog không tái sử dụng page ID do RID thiếu page incarnation; caller chịu trách nhiệm graph integrity và khóa độc quyền. Transaction manager, SQL integration và fault/recovery còn mở. |

| 26/11/2026 | B04, B08, C02–C05 | Local Developer | Fixture checkpoint mở rộng PASS (`build/roadmap-storage-checkpoint-full.log`), full regression trước owner PASS (`build/roadmap-storage-transaction-regression.log`), fixture owner ban đầu PASS (`build/roadmap-storage-database.log`): khóa một writer, commit/rollback, startup redo page, publish checkpoint, reopen, từ chối thiếu segment checkpoint và giải phóng lock. | Owner mutable thử nghiệm; chưa có SQL integration, toàn graph integrity, tự động checkpoint/retention, CI. C02–C06 vẫn mở. |

| 26/11/2026 | C02–C06 | Local Developer | Fixture owner mở rộng PASS (`build/roadmap-storage-repair-test.log`): second owner cùng process bị từ chối, torn BEGIN và PAGE_IMAGE, giữ nguyên prefix, ABORT transaction pending và LSN liên tục, COMMIT trước torn tail được redo, CRC đầy đủ sai bị từ chối và file giữ nguyên. Recovery sync WAL/thư mục trước redo. | Thay prefix qua staging/rename vì chưa có truncate native; stage bỏ lại fail closed, giới hạn active segment 128; chưa fault-test crash mọi ranh giới hoặc nghiệm thu production SQL. |

| 26/11/2026 | C02–C05 | Local Developer | Genesis mutable native PASS (`build/roadmap-storage-create-test.log`): UUID hợp lệ, data staging sync/hardlink/dirsync, checkpoint 1, reopen và commit đầu LSN 5; từ chối UUID zero, database đã có và thư mục có file ngoài, giữ dữ liệu. | Caller cung cấp UUID và thư mục riêng đã tồn tại. Không tự tiếp tục initialization dang dở sau crash, chưa fault-test genesis; SQL vẫn JSON. |

| 26/11/2026 | B03–B08, B16, C02–C06 | Local Developer | `make -j3 test-storage` exit 0 (`build/roadmap-storage-owner-regression.log`), gồm I/O, fault EFBIG/ENOENT/EACCES, lock, WAL codec, transaction, checkpoint, owner/torn-tail, scalar/page/heap/index/catalog. Genesis fixture build và runner riêng exit 0 (`build/roadmap-storage-create-test.log`, `build/roadmap-storage-create-runner.log`); đưa fixture vào default gate sau lượt regression. 414 hằng PASS. | Full regression trước khi thêm target genesis, các fixture đã chạy riêng trên cùng source storage; chưa rerun toàn gate mới, chưa clean bootstrap/CI, full graph integrity, SQL integration, crash matrix và retention. Không thay đổi trạng thái checklist. |

**Công việc bắt đầu:** A01–A08, sau đó B01–B08 theo thứ tự phụ thuộc. Các quyết định format page, cơ chế WAL, isolation, worker model và giao thức mở rộng cần được ghi thành đặc tả trước khi khóa thiết kế.
