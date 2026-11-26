# Toolchain và primitive V++ (A04)

Pin dùng cho release/CI: `distribution/VPP_REVISION`. CI checkout commit chính xác trước bootstrap macOS ARM64 / Linux x86-64. Local 26/11/2026: Apple M3 Pro, 36 GiB, Darwin ARM64; V++ checkout `0a71d50d8d201218f23434eed62364a7b176a8b5` khác pin `8280b39a956080b41506273a8b988eb692d5b7cb`. Test local phải ghi revision thực tế; checkout có pin không đồng nghĩa binary được build từ pin.

| Primitive | Quan sát tại source pin | Hành động |
| --- | --- | --- |
| Byte buffer | `chuỗi thành byte máy ảo`, `chuỗi từ byte máy ảo`, strict decoder `giải mã bảng mã`, IEEE-754 bit primitives | Dùng cho codec, test round-trip và malformed input. |
| File offset | `tệp thô dịch` và `tệp thô vị trí`, offset i32 | B03 cần offset 64 bit hoặc giới hạn file tường minh. |
| Raw I/O | `tệp thô đọc/ghi`, buffer tới 65536 byte; open mode 0 đọc, 1 ghi truncate, 2 nối | Cần mode read/write không truncate và kiểm thử short I/O. |
| Flush | `Luồng Tệp.đẩy đệm` | Chưa có API fsync/fdatasync hoặc directory sync trong raw file interface; C02 không thể nghiệm thu durability bằng flush. |
| Atomic rename | `đổi tên tệp` | Có API; kiểm thử trên cùng filesystem. |
| File lock | `thử khóa tệp`, `mở khóa tệp` | Có API; kiểm thử đa tiến trình, crash và nền tảng. |
| Timer | `thời gian đơn điệu mili giây` | Có API, engine timing hiện hành. |
| Concurrency | `chạy luồng`, `chờ luồng`, `hủy luồng` | Cần xác minh shared state, locking, AOT/platform trước worker/MVCC. |
| Socket/TLS | `đầu nối giao vận tin cậy lắng nghe(cổng, hàng đợi)` và TLS `.mở(cổng, hàng đợi)` | Chưa có bind-address argument; E01 cần primitive mới trên toolchain. |

Bảng này là kiểm tra source API, không phải kết quả kiểm thử runtime. Không tự đổi V++ pin để che sai khác toolchain. Các primitive thiếu cần thay đổi ở V++ và nghiệm thu tại revision mới trước khi VDB phụ thuộc vào chúng.

Kiểm tra bổ sung trên checkout local `0a71d50d8d201218f23434eed62364a7b176a8b5`: `gói/nhập xuất/tệp thô.vi` vẫn chỉ cho mode 0–2 và offset i32. `gói/nhập xuất/bộ đệm tệp.vi` có vòng lặp xử lý short read/write và EINTR, kể cả `ghi khối trực tiếp`; chưa có fault-injection test cho các nhánh này. `đẩy đệm` gọi primitive ghi để chuyển dữ liệu sang OS, không gọi fsync. `scripts/ASM/common/posix/vpp_file_primitives.S` cung cấp syscall ABI thấp tầng, chưa tạo API sync tệp/thư mục ở V++. Do đó có thể triển khai reader tuần tự và codec với toolchain hiện có, còn mutable page writer và durable commit cần bổ sung primitive và nghiệm thu native trên từng nền tảng.
