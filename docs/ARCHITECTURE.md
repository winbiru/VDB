# VDB 0.1 — Kiến trúc hiện hành

## Ranh giới và đường thực thi

| Thành phần | Entry point / module | Trách nhiệm |
| --- | --- | --- |
| CLI | `vdb` | Chuẩn hóa đường dẫn, kiểm tra catalog, lấy khóa thư mục, staging và công bố snapshot. |
| Engine | `src/chinh.vi`, `src/engine.vi` | Đọc toàn bộ catalog JSON, parse và thực thi một batch, trả JSON từng kết quả. |
| SQL | `src/lexer.vi`, `src/parser.vi`, `src/command/` | Lexer/parser, DDL, DML, constraint, transaction và kiểm tra catalog. |
| Optimizer | `src/optimizer/`, `src/algorithm/` | Thống kê, lập kế hoạch join/predicate, B+ tree, aggregate, sort, distinct. |
| TCP/TLS server | `server/server.vi`, `server/session.vi`, `server/transaction.sh` | Framing, xác thực token chung, database theo session, gọi CLI, optimistic transaction. |
| VDBC | `driver/vdb_client.vi`, `driver/vdbc*.vi` | Wire v1, URL, statement, result, metadata, exception. |
| Adapter | `examples/vdb_client.py`, `jdbc/` | Python client mẫu và Java JDBC adapter sử dụng wire v1. |
| Studio | `studio/server.vi`, `studio/index.html`, `studio/serve`, `studio/macos_arm64.S` | HTTP local, cấu hình kết nối, editor, schema, quản trị local hoặc gọi VDBC remote, cửa sổ WKWebView macOS. |

```mermaid
flowchart TD
  D[VDBC / Python / JDBC] --> S[TCP / TLS server]
  U[Studio browser / desktop] --> H[Studio HTTP]
  H --> D
  H --> C[CLI vdb]
  S --> C
  S --> T[transaction.sh]
  T --> C
  C --> E[V++ engine]
  E --> P[Lexer / parser / commands]
  P --> O[Optimizer / algorithms]
  C --> F[(JSON catalog v1)]
  E --> W[Private staged catalog]
  W --> C
```

## Format catalog JSON v1

Root chứa `version: 1` và `databases`. Database `DEFAULT` luôn tồn tại; tên định danh được chuẩn hóa uppercase. Mỗi database chứa `name`, `tables` và danh sách `views` khi có. Mỗi bảng chứa `name`, `columns`, `rows`, tùy chọn `indexes`, `foreign_keys`, `optimizer_statistics`. Cột có `name`, `type`, `limit`, `primary`, `required`, `unique` theo các hằng khóa trong `src/constants.vi`. Các hàng là mảng giá trị theo thứ tự cột. INT theo miền i32 của engine hiện hành; REAL theo biểu diễn binary64 của V++; BOOLEAN có thể xuất hiện dưới dạng 0/1 hoặc boolean JSON. TEXT/VARCHAR là chuỗi Unicode; NULL là JSON null. Index và thống kê là dữ liệu dẫn xuất, không phải API ổn định. View lưu query AST và schema. `src/command/catalog.vi` xác minh cấu trúc, constraint, view và xây lại index khi restore.

## Ghi dữ liệu và transaction

1. CLI lấy khóa `<catalog>.lock` bằng `mkdir`, đọc SQL vào thư mục staging cùng filesystem, chạy engine với `VDB_SQL`, `VDB_DATA`, `VDB_STAGE`, `VDB_STATUS`.
2. Engine nạp catalog, thực thi tuần tự, kiểm tra FK sau các lệnh thay đổi. BEGIN lưu snapshot in-memory; ROLLBACK phục hồi snapshot. Khi có lỗi hoặc transaction còn mở, engine không ghi trạng thái OK.
3. CLI chỉ công bố staging bằng rename sau khi trạng thái OK. Backup sao chép snapshot nguồn dưới khóa, restore kiểm tra rồi dùng hard link để tạo đích mới không ghi đè.
4. Giao dịch server qua nhiều request lưu `base.json` và `catalog.json` trong thư mục riêng. Mỗi query chạy CLI trên stage. COMMIT lấy khóa catalog và so sánh byte toàn file với base, công bố nếu không có xung đột. Disconnect/rollback xóa stage trong luồng xử lý bình thường.
5. Studio local gọi CLI; Studio remote gọi VDBC. Các thao tác dữ liệu vẫn đi qua CLI server. Studio state riêng không thuộc catalog SQL.

Giới hạn: rename là công bố nguyên tử khi cùng filesystem nhưng chưa có đảm bảo fsync file/thư mục, WAL hoặc crash recovery. Khóa thư mục có thể tồn tại sau SIGKILL. Không có MVCC theo row, page cache, streaming hay worker pool truy vấn. TCP giữ nhiều kết nối nhưng thực thi query tuần tự; TLS phục vụ tuần tự một phiên. Token chung có quyền trên toàn catalog. Native TCP và TLS hiện bind wildcard.

## Giao diện storage tương lai

Engine cần phụ thuộc storage/transaction interface cho catalog metadata, heap scan/lookup/mutation, index lookup/range/mutation và snapshot. Page layer sở hữu allocation, checksum, buffer pin/unpin và I/O; WAL/transaction manager kiểm soát thứ tự commit và flush. Parser chỉ tạo AST; planner dùng thống kê/index metadata; server giữ session và quyền. Migration là công cụ offline riêng, không tự đổi file khi mở. Xem [đề xuất format page](STORAGE_FORMAT.md) và [ma trận tương thích](COMPATIBILITY.md).
