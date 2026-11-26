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

## Cập nhật 26/11/2026: random-write và sync

Checkout local `3d97a734cc315a42d1e3f96a74009aeac163bf21` bổ sung mode 3 (đọc/ghi không truncate), `tệp thô ghi tại`, `tệp thô đồng bộ` và `tệp thô đồng bộ thư mục`. Cache runtime prebuilt cũ từng khiến pwrite/fsync/dirsync trả lỗi 22; đã tái tạo runtime từ source mới bằng seed i32 hoạt động và build lại compiler native. Bootstrap không dùng prebuilt từng bị SIGKILL (137, chưa xác định nguyên nhân). `scripts/test/fixtures/native_file_seek.vi` PASS native macOS ARM64; log `build/roadmap-vpp-native-seek.log`. `VDB_IO_TEST_MODE=raw` PASS (`build/roadmap-storage-io-raw.log`): overwrite/append/reopen không truncate, đọc chính xác, file sync, directory sync và từ chối đồng bộ thư mục trên regular file. VDB giới hạn offset theo seek/tell i32; macOS dùng fsync thông thường, Windows directory sync chưa hỗ trợ ở revision này.

Hai primitive vẫn thiếu ở runtime native tại revision này:

- `thử khóa tệp` gọi opcode 229 `OP_VM_MACHINE_FILE_LOCK`; fixture lock thoát 1 với runtime error 22, host ABI khai báo arity nhưng chưa xử lý opcode. Cần khóa độc quyền không blocking trên file descriptor, errno/EINTR, tự giải phóng khi đóng/process chết và kiểm thử nhiều process.
- `thử liên kết cứng` gọi opcode 220; `gói/máy ảo/host ABI.vi` trả -1 tường minh. Fixture WAL thoát 1 với `VDB WAL: không thể công bố segment mới`. Cần hardlink nguyên tử không ghi đè đích (hoặc primitive publish no-clobber tương đương), errno và test cùng filesystem.

Giữ pin CI hiện tại cho đến khi các gate tương ứng được nghiệm thu. Các test riêng `raw`, `lock`, `wal`, `replay` chỉ dùng thư mục fixture riêng; target `make test-storage-io` mặc định chạy toàn bộ và vẫn phải thất bại nếu lock/publish chưa hỗ trợ. Không dùng kết quả raw để đánh dấu hoàn thành A04/B03/C02. Chưa có bằng chứng clean bootstrap và CI hai nền tảng ở revision mới.

## Cập nhật 26/11/2026: đủ năm primitive cho WAL writer

Revision `b046ae38bd8fd95c29e593cc83caea48aa6a8a1e` bổ sung native file lock và hard link bên cạnh random-write, fsync và directory sync. Remote `winbiru/VXX` trả đúng SHA tại nhánh `Feature/Random-write,fsync,Directory-sync`. Đã tái tạo runtime từ source bằng seed i32 hoạt động và build `vpp-cli` trên macOS ARM64 (`build/roadmap-vpp-b046ae3-build.log`); fixture native `native_file_seek.vi` PASS (`build/roadmap-vpp-b046ae3-seek.log`), bao gồm hard link không ghi đè, ENOENT, khóa trùng và lấy lại khóa. `make test-storage-io` PASS (`build/roadmap-storage-io-b046ae3.log`), bao gồm hai tiến trình cạnh tranh khóa, giải phóng khi kill, ghi WAL dở dang với EFBIG không thay đổi data file, commit WAL-before-data và mở lại. Pin release/CI đã chuyển sang revision này và `test-storage` yêu cầu gate I/O đầy đủ trên macOS/Linux.

Kết quả trên là local macOS sử dụng prebuilt i32 từ source mới; clean bootstrap từ seed phân phối và CI Linux/macOS chưa được xác nhận. Windows directory sync vẫn trả lỗi unsupported theo fixture upstream. ENOSPC, lỗi fsync thực tế, atomic rename và các primitive concurrency/socket/TLS vẫn cần nghiệm thu đầy đủ theo A04/B03. Chưa xác nhận durable SQL commit; cần tích hợp engine, recovery và crash tests.
