# Ma trận tương thích VDB

| Giao diện | Hiện hành | Chính sách |
| --- | --- | --- |
| Catalog JSON | `version: 1` | Giữ khả năng đọc/backup/restore trong giai đoạn chuyển đổi. Version lạ phải bị từ chối. |
| Binary storage | Chưa hỗ trợ | Format riêng có magic/version. Không mở hoặc ghi đè JSON tự động. Migration offline tới file mới và kiểm tra logic trước cutover. |
| Wire protocol | v1, JSON, frame 1 MiB | Client v1 tiếp tục dùng feature set v1. Thay đổi tùy chọn cần capability; thay đổi framing/semantics không tương thích cần wire version mới. |
| VDBC native | SDK theo `VERSION` và `distribution/VPP_REVISION` | SDK/client cần dùng cùng ABI/toolchain đã kiểm thử. URL legacy vẫn được hỗ trợ. |
| JDBC | Adapter ban đầu trên wire v1 | Chỉ công bố API JDBC được kiểm thử; tính năng thiếu trả lỗi unsupported. |
| Python | Client mẫu wire v1 | Chưa cam kết DB-API 2.0. |
| ODBC, ORM, Node, .NET, Go, Rust, C ABI | Chưa nghiệm thu | Chỉ đưa vào ma trận hỗ trợ khi có package và contract test. |
| macOS ARM64, Linux x86-64 | CI cấu hình hai platform | Kết quả CI theo từng revision; TLS Linux phụ thuộc primitive/toolchain. |
| Windows native | Chưa nghiệm thu | Không công bố hỗ trợ production. |

## Quy tắc thay đổi

- Version catalog độc lập với version VDB và wire. Reader từ chối version không hiểu trước khi sửa dữ liệu; format mới cần migration có kiểm tra và rollback bằng bản sao cũ.
- Wire giữ các trường hiện hành, thêm trường tùy chọn và capability có fallback. Khi không tương thích, báo lỗi version rõ ràng; không fallback TLS sang plaintext.
- SDK và adapter phát hành theo version riêng nếu ABI/API khác chu kỳ engine. Release notes nêu platform, toolchain pin, capability, thay đổi phá vỡ tương thích và quy trình nâng cấp.
- Không xem backup JSON là bằng chứng durability. Release chỉ tuyên bố các khả năng đã có test và artifact tương ứng.

Đặc tả wire: [server/PROTOCOL.md](../server/PROTOCOL.md). Toolchain: [distribution/VPP_REVISION](../distribution/VPP_REVISION).
