# VDBC — Vietnam Database Connectivity

SDK mã nguồn V++ cho ứng dụng kết nối VDB Server qua Wire Protocol v1.
Phiên bản SDK nằm trong `VERSION`, đồng bộ với VDB cùng đợt phát hành.
`VPP_REVISION` ghi commit V++ dùng để build và kiểm thử SDK.

## Sử dụng

Cần VDK/V++ tương thích với revision trên. Giữ thư mục `driver/` và
`examples/` cùng cấp. Có thể sao chép `driver/` vào dự án V++ của bạn,
giữ nguyên các tệp trong thư mục để các import nội bộ hoạt động.

Kiểm tra SHA-256 trước khi giải nén gói phát hành:

```sh
# Linux
sha256sum -c vdbc-sdk.tar.gz.sha256
# macOS
shasum -a 256 -c vdbc-sdk.tar.gz.sha256
tar -xzf vdbc-sdk.tar.gz
cd vdbc-sdk
vpp build examples/vdbc_application.vi -o vdbc-application
```

Kết nối tới VDB Server đã được cấu hình TLS, với CA Ed25519 PEM tương ứng,
hostname khớp DNS SAN và token của server:

```sh
VDBC_URL='vdbc:vdb+tls://localhost:8686/DEFAULT' \
VDBC_TIMEOUT_MS=300000 VPP_DNS_VI_HOSTS_FILE=/etc/hosts \
VDB_TLS_CA_FILE=/path/to/ca.pem VDB_SERVER_TOKEN='<token>' ./vdbc-application
```

Với hostname localhost, bảng hosts cần chứa `127.0.0.1 localhost`.
Với máy chủ khác, cấu hình bộ phân giải tên miền V++ phù hợp.
Scheme URL không phân biệt chữ hoa/thường. Hai dạng cũ `vdbc://` và `vdbc+tls://` vẫn được hỗ trợ.

TCP thử nghiệm trong mạng cô lập sử dụng URL `vdbc:vdb://127.0.0.1:8686/DEFAULT`.

Ứng dụng V++ trong thư mục `examples/` có thể import
`..driver.vdbc.Kết Nối VDBC`. API cung cấp truy vấn tham số, metadata,
tập kết quả, ngoại lệ có SQLSTATE, commit và rollback.
Xem `PROTOCOL.md` và ví dụ đi kèm để biết chi tiết.
TLS 1.3 hiện ở giai đoạn thử nghiệm; SDK cần V++ khi biên dịch ứng dụng.
