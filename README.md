# VDB — Vietnam Database

[![CI / Release](https://github.com/winbiru/VDB/actions/workflows/ci.yml/badge.svg)](https://github.com/winbiru/VDB/actions/workflows/ci.yml)
[![GitHub Release](https://img.shields.io/github/v/release/winbiru/VDB)](https://github.com/winbiru/VDB/releases)

**Hệ quản trị cơ sở dữ liệu quan hệ được xây dựng bằng ngôn ngữ lập trình Việt Nam [V++](https://github.com/winbiru/VXX).**

Từ câu lệnh SQL đầu tiên đến bộ tối ưu truy vấn và giao diện quản trị, VDB hướng tới một nền tảng dữ liệu độc lập do người Việt phát triển. Engine được viết bằng V++ (`.vi`), hoạt động độc lập với SQLite, MySQL và PostgreSQL.

![VDB Studio — giao diện quản trị cơ sở dữ liệu](docs/images/vdb-studio.png)

*VDB Studio 0.1.0 — khám phá database, viết SQL, chỉnh sửa dữ liệu và theo dõi thời gian thực thi trong cùng một không gian làm việc.*

## ✨ Tính năng nổi bật

- **SQL quen thuộc:** tạo database, bảng, view; thêm, sửa, xóa và truy vấn dữ liệu với `JOIN`, `GROUP BY`, `HAVING`, `ORDER BY`, `DISTINCT` và `LIMIT`.
- **Tối ưu truy vấn:** chỉ mục B+ tree đơn và đa cột, thống kê dữ liệu, `ANALYZE`, `EXPLAIN`, lựa chọn thuật toán JOIN theo chi phí và sắp xếp thứ tự JOIN.
- **Toàn vẹn dữ liệu:** khóa chính, khóa ngoại, `UNIQUE`, `NOT NULL`, giao dịch theo batch với `BEGIN`, `COMMIT`, `ROLLBACK` và sao lưu, phục hồi catalog.
- **VDB Studio:** nhiều kết nối cục bộ, trình soạn thảo SQL có gợi ý, thiết kế bảng, khám phá schema, chỉnh sửa kết quả truy vấn được hỗ trợ và xuất CSV.
- **CLI độc lập:** thực thi SQL trực tiếp hoặc từ tệp, tích hợp vào script và mở Studio chỉ với một lệnh.

## 🚀 Bắt đầu

### Cài đặt

Tải gói và checksum tương ứng tại [GitHub Releases](https://github.com/winbiru/VDB/releases) khi được phát hành. Gói binary chứa engine và Studio, cài theo tài khoản người dùng và không cần cài V++.

| Nền tảng | Gói cài đặt | Studio |
| --- | --- | --- |
| macOS Apple Silicon | `vdb-macos-arm64.tar.gz` | Desktop native |
| Linux x86-64 | `vdb-linux-x64.tar.gz` | Trình duyệt |

Sau khi kiểm tra SHA-256 và giải nén gói, chạy `./install.sh` hoặc mở **VDB Setup.app** trên macOS. Gói macOS hiện ký ad-hoc, chưa notarize. Gói Linux đang chờ kiểm thử CI; macOS đã kiểm thử gói cục bộ và đang chờ nghiệm thu GUI.

```sh
export PATH="$HOME/.local/bin:$PATH"
vdb --version
vdb -e "SHOW DATABASES;"
vdb studio
```

Để cập nhật, đóng Studio rồi chạy `vdb update`.

### VDBC SDK

Tải `vdbc-sdk.tar.gz` và `vdbc-sdk.tar.gz.sha256` từ cùng GitHub Release.
SDK chứa thư viện VDBC thuần V++, ứng dụng mẫu, đặc tả giao thức, phiên bản và revision V++ tương thích. Kiểm tra checksum, giải nén và build ứng dụng mẫu theo README trong SDK. SDK phát hành cùng phiên bản VDB và cần VDK tương thích để biên dịch ứng dụng.

### CI/CD và phát hành

GitHub Actions build và kiểm thử VDB/VDBC trên macOS ARM64 và Linux x86-64 với V++ tại revision đã ghim. Push nhánh, pull request và chạy thủ công chỉ tạo artifact kiểm thử. Push tag `vMAJOR.MINOR.PATCH` trùng với `VERSION` sẽ tự động phát hành cả hai sản phẩm khi toàn bộ matrix CI thành công.

```sh
make release             # Đóng gói VDB theo nền tảng hiện tại và VDBC SDK
make test-release        # Kiểm tra cài đặt/cập nhật VDB và biên dịch SDK đã giải nén
make release-vdbc        # Chỉ đóng gói VDBC
make test-release-vdbc   # Chỉ kiểm tra SDK
```

Sau khi commit mã nguồn và `VERSION` của đợt phát hành, tạo tag trên commit đó và push:

```sh
git tag "v$(cat VERSION)"
git push origin "v$(cat VERSION)"
```

Release bao gồm gói VDB macOS ARM64, VDB Linux x86-64 và VDBC SDK, mỗi gói có checksum SHA-256. Tên asset VDB giữ nguyên để `vdb update` tiếp tục hoạt động.

### Build từ mã nguồn

**Yêu cầu:** VDK (V++ Development Kit), Make và toolchain native phù hợp (Xcode Command Line Tools trên macOS, Clang/LLD trên Linux).

Tải [VDK mới nhất tại GitHub Releases](https://github.com/winbiru/VXX/releases/latest), chọn gói đúng hệ điều hành và kiến trúc CPU, kiểm tra SHA-256, giải nén rồi thêm thư mục `bin` của VDK vào `PATH`.

```sh
vdk phiên bản
vdk chẩn đoán
vpp --version
```

Nếu phiên bản VDK phát hành chưa tương thích, build V++ theo [hướng dẫn V++](https://github.com/winbiru/VXX#readme) tại revision đã ghim trong [VPP_REVISION](distribution/VPP_REVISION).

```sh
git clone https://github.com/winbiru/VDB.git
cd VDB
make VPP="$(command -v vpp)"
./vdb --version
./vdb --db data/demo.json -f examples/demo.sql
./vdb studio --db data/demo.json
```

### Snapshot binary offline (thử nghiệm từ mã nguồn)

```sh
python3 distribution/migrate-binary.py source.json destination.vdb
python3 distribution/migrate-binary.py --verify destination.vdb
python3 distribution/migrate-binary.py --backup destination.vdb backup.vdb
python3 distribution/migrate-binary.py --copy backup.vdb recovered.vdb
python3 distribution/migrate-binary.py --restore recovered.vdb restored.json
```

Công cụ chuyển đổi hai chiều JSON v1 và snapshot binary, kiểm tra toàn vẹn, sao lưu và khôi phục bản sao binary offline. Khôi phục JSON tái tạo index và kiểm tra constraint; file đích chỉ được công bố sau khi xác minh, không ghi đè file có sẵn. Engine SQL hiện vẫn mở catalog JSON. Chỉ dùng trên bản sao thử nghiệm; chưa hỗ trợ cập nhật binary tại chỗ, WAL và durability. Xem [đặc tả storage](docs/STORAGE_FORMAT.md).

### VDB TCP Server (thử nghiệm)

Biên dịch server từ mã V++ và khởi chạy với một catalog riêng trong môi trường phát triển cô lập.

```sh
make VPP="$(command -v vpp)" build/vdb-server
VDB_SERVER_TOKEN="$(openssl rand -hex 32)" ./vdb server --db data/server.json --port 8686 --allow-insecure-listen
```

Trong terminal khác, đặt `VDB_SERVER_TOKEN` trùng với giá trị sử dụng khi khởi chạy và kết nối bằng Python client mẫu.

```sh
VDB_SERVER_TOKEN='<token của server>' python3 examples/vdb_client.py --host 127.0.0.1 --port 8686 --sql 'SHOW DATABASES;'
```

Giao thức thử nghiệm sử dụng TCP với JSON UTF-8 có độ dài khung 4 byte, handshake token, `ping/pong`, chọn database cho mỗi phiên và truy vấn SQL theo batch. Python client cung cấp `VDBClient.ping()`, `VDBClient.use_database("DEMO")`, `VDBClient.query(sql, params=None)` và `begin()`/`commit()`/`rollback()` để giao dịch qua nhiều request; CLI Python mẫu có `--database demo`. Server áp dụng database đã chọn cho từng request, còn `USE` viết trong SQL chỉ có tác dụng trong batch đó. Thêm `--client-timeout-ms 5000` khi chạy server để thay đổi timeout socket của mỗi client (mặc định 30000 ms). V++ server hiện lắng nghe trên mọi interface và hỗ trợ TLS 1.3 native; phân quyền theo người dùng chưa có. Chỉ chạy server TCP trực tiếp trong mạng thử nghiệm cô lập. Xem [đặc tả giao thức](server/PROTOCOL.md) để biết giới hạn và định dạng request/response.

### VDBC — Vietnam Database Connectivity (V++)

**VDBC** là API kết nối chính thức dành cho ứng dụng V++, được triển khai bằng V++ tại `driver/vdbc.vi`. VDBC sử dụng `driver/vdb_client.vi` để trao đổi VDB Wire Protocol v1 với server. Ứng dụng dùng URL `vdbc:vdb://host:port/database` cho TCP. Dùng `vdbc:vdb+tls://host:port/database` để kết nối qua TLS 1.3 của V++. Hai dạng URL cũ `vdbc://` và `vdbc+tls://` vẫn được hỗ trợ để tương thích. Driver xác minh chứng chỉ và hostname trước khi gửi token. Cấu hình một chứng chỉ CA Ed25519 dạng PEM qua `VDB_TLS_CA_FILE` hoặc tham số thứ tư của `Kết Nối VDBC(url, token, timeout, tệp_ca)`. Lỗi thiết lập TLS trả `TLS_ERROR` (`08001`) và không chuyển sang TCP. Cổng mặc định là `8686`, database mặc định là `DEFAULT`. TCP hỗ trợ hostname ASCII và IPv4; TLS yêu cầu DNS hostname khớp SAN của chứng chỉ và chuỗi chứng chỉ Ed25519. TLS V++ hiện là triển khai thử nghiệm, sử dụng X25519 và ChaCha20-Poly1305. Bắt tay bằng V++ thuần có thể mất nhiều thời gian; với TLS native, có thể đặt timeout client và server đến 300000 ms khi thử nghiệm.

### VDB Server TLS 1.3 native

VDB Server dùng TLS listener của V++ với chứng chỉ lá Ed25519 PEM được ký trực tiếp bởi CA Ed25519 tin cậy, có SAN DNS khớp hostname và mục đích serverAuth. Khóa riêng là seed Ed25519 32 byte dạng nhị phân. Với khóa Ed25519 PKCS#8 PEM đã có, chuyển đổi seed và giới hạn quyền đọc như sau:

```sh
umask 077
python3 - /path/to/server-key.pem /path/to/server-seed.bin <<'PYTHON'
import subprocess, sys
from pathlib import Path
der = subprocess.check_output(["openssl", "pkey", "-in", sys.argv[1], "-outform", "DER"])
prefix = bytes.fromhex("302e020100300506032b657004220420")
if not der.startswith(prefix) or len(der) != len(prefix) + 32:
    raise SystemExit("Expected an Ed25519 PKCS#8 private key")
with Path(sys.argv[2]).open("xb") as output:
    output.write(der[len(prefix):])
PYTHON
chmod 600 /path/to/server-seed.bin
VDB_SERVER_TOKEN='<token ít nhất 32 ký tự>' ./vdb server --db data/server.json --port 8686 --tls-cert /path/to/server-cert.pem --tls-key /path/to/server-seed.bin --client-timeout-ms 300000
```

Chế độ TLS chỉ mở listener mã hóa trên cổng đã chọn, không cần proxy hoặc Python khi chạy server. Không dùng chung các cờ TLS với `--allow-insecure-listen`. Giữ khóa riêng ngoài repository. Ví dụ với chứng chỉ SAN DNS:localhost:

```sh
VDB_SERVER_TOKEN='<token của server>' python3 examples/vdb_client.py --host localhost --port 8686 --timeout 300 --tls --ca-file /path/to/trusted-ca.pem --sql 'SHOW DATABASES;'
```

Server TCP hỗ trợ tối đa 64 kết nối mở, mỗi kết nối có phiên độc lập; các truy vấn vẫn được thực thi tuần tự. TLS native vẫn ở giai đoạn thử nghiệm, phục vụ một kết nối tại một thời điểm và chưa hỗ trợ xác thực chứng chỉ client.

### Kết nối từ ứng dụng V++

Biên dịch và chạy ứng dụng V++ mẫu sau khi server ở trên đã khởi động. Dùng cùng giá trị token tại server.

```sh
make VPP="$(command -v vpp)" build/vdbc-application
VDBC_URL='vdbc:vdb://127.0.0.1:8686/DEFAULT' VDB_SERVER_TOKEN='<token của server>' ./build/vdbc-application
# Với chứng chỉ server Ed25519 có SAN DNS:localhost và CA tương ứng:
VPP_DNS_VI_HOSTS_FILE=/etc/hosts VDBC_URL='vdbc:vdb+tls://localhost:8686/DEFAULT' VDBC_TIMEOUT_MS=300000 VDB_TLS_CA_FILE=/path/to/trusted-ca.pem VDB_SERVER_TOKEN='<token của server>' ./build/vdbc-application
```

Trong ví dụ local, `VPP_DNS_VI_HOSTS_FILE` cho phép V++ phân giải hostname qua bảng hosts (cần có `127.0.0.1 localhost`). Khi dùng DNS thực, cấu hình resolver của V++ phù hợp.

Ví dụ sử dụng từ một tệp V++ đặt trong thư mục `examples/`, giả sử đã tạo bảng `demo.names`:

```text
nhập ..driver.vdbc.Kết Nối VDBC;
nhập gói.hệ thống.môi trường.đọc biến môi trường;

hàm chính() {
    token = đọc biến môi trường("VDB_SERVER_TOKEN", "");
    kết nối = Kết Nối VDBC("vdbc:vdb://127.0.0.1:8686/demo", token);
    thử {
        nếu (kết nối.ping()) {
            câu = kết nối.chuẩn bị("SELECT label FROM names WHERE id = ?;");
            câu.gắn(1, 2);
            kết quả = câu.thực thi();
            in kết quả;
            câu.đóng();
        };
    } bắt lỗi(e) {
        kết nối.đóng();
        ném e;
    };
    kết nối.đóng();
};
```

API VDBC còn hỗ trợ `truy vấn(sql)`, `truy vấn tham số(sql, danh sách)`, `chọn database(tên)`, `bắt đầu giao dịch()`, `xác nhận giao dịch()`, `hoàn tác giao dịch()` và `đóng()`. `Câu Lệnh VDBC` hỗ trợ gắn tham số theo vị trí bắt đầu từ 1, thực thi lại và xóa tham số. Đây là chuẩn bị câu lệnh ở phía client. Server hiện thay placeholder `?` bằng SQL literal đã escape theo từng request. Giao dịch qua nhiều request dùng bản sao tạm của toàn catalog, có kiểm tra xung đột optimistic khi commit và rollback khi mất kết nối; chưa có MVCC, WAL, thực thi truy vấn song song hoặc phục hồi giao dịch sau sự cố. Prepared statement thực sự trong engine và phân quyền vẫn đang phát triển. VDBC chỉ nên dùng với server cô lập hoặc endpoint TLS được cấu hình phù hợp.

VDBC cung cấp **Tập Kết Quả** (`driver/vdbc_result.vi`) và **Ngoại Lệ VDBC** (`driver/vdbc_exception.vi`), đều viết bằng V++. Các API `truy vấn kết quả(sql)`, `truy vấn tham số kết quả(sql, tham số)` và `Câu Lệnh VDBC.thực thi kết quả()` trả về `Tập Kết Quả VDBC`; các API `truy vấn`/`thực thi` cũ vẫn trả danh sách thô. Ví dụ dùng trong khối `thử` sau khi đã kết nối:

```text
tập = kết nối.truy vấn kết quả("SELECT label FROM names;");
khi (tập.tiếp()) {
    in tập.lấy("LABEL");  // Hoặc tập.lấy(1), chỉ số cột từ 1
};
tập.đóng();
```

Một batch có nhiều kết quả: dùng `tiếp kết quả()` để chuyển kết quả, `số kết quả()`, `số cột()`, `số hàng()`, `tên cột(vị trí)`, `số hàng ảnh hưởng()` để đọc metadata và `là null(cột)` để phân biệt NULL. Dữ liệu được nạp toàn bộ trong giới hạn khung hiện có. VDBC ném đối tượng `Ngoại Lệ VDBC` có `code`, `sqlstate`, `message`; sử dụng `bắt lỗi(e)` và `e.thông điệp()` để hiển thị lỗi. Các lỗi từ server giữ `code`/`sqlstate` qua lớp driver. Tham khảo [PROTOCOL.md](server/PROTOCOL.md) để xem quy ước lỗi và hạn chế hiện tại.

**Metadata API V++** (`driver/vdbc_metadata.vi`) được lấy bằng `metadata = kết nối.siêu dữ liệu()`. `metadata.danh sách database()` trả danh sách tên database, `metadata.danh sách bảng()` trả danh sách bảng thuộc database hiện được chọn, và `metadata.danh sách cột("names")` trả danh sách từ điển có các khóa `name`, `type`, `size`, `not_null`, `unique`, `primary_key`. Ví dụ:

```text
metadata = kết nối.siêu dữ liệu();
in metadata.danh sách database();
in metadata.danh sách bảng();
in metadata.danh sách cột("names");
```

Metadata dùng SQL `SHOW DATABASES`, `SHOW TABLES`, `DESCRIBE` của VDB nên phản ánh trạng thái catalog tại thời điểm truy vấn. Các cờ `not_null`, `unique`, `primary_key` được chuẩn hóa về `đúng/sai` của V++ (runtime hiện biểu diễn bằng `1/0`). `danh sách cột` nhận tên bảng dạng định danh ASCII đơn, tự chuyển sang chữ hoa và từ chối ký tự đặc biệt với `Ngoại Lệ VDBC` mã `INVALID_IDENTIFIER` (`42000`). Phản hồi thiếu cấu trúc metadata hoặc chứa cờ không hợp lệ được báo `INVALID_METADATA` (`HY000`).

Chạy bộ kiểm thử VDBC offline, TCP và TLS thật bằng `make test-server-offline` và `make test-server`. Để kiểm tra riêng TLS native, dùng `make build/vdb-server build/vdbc-application all` rồi `python3 tests/server_protocol.py --native-tls`. Chi tiết API và định dạng giao thức nằm trong [PROTOCOL.md](server/PROTOCOL.md).

## 💻 Thử một truy vấn

Ví dụ với catalog được tạo từ [demo.sql](examples/demo.sql), tìm các sản phẩm có giá từ 60.000 đồng trở lên.

```sql
USE kho;
SELECT ten, gia
FROM san_pham
WHERE gia >= 60000
ORDER BY gia DESC;
```

| TEN | GIA |
| --- | ---: |
| Cà phê Buôn Ma Thuột | 120000 |
| Trà Thái Nguyên | 85000 |

## 🛠️ Phát triển

```sh
make test
make test-studio-state
make test-studio
python3 tests/server_protocol.py --offline
make test-server
make benchmark-joins
```

VDB hiện ở giai đoạn MVP, chạy cục bộ với catalog JSON có phiên bản định dạng. Lộ trình tiếp theo gồm lưu trữ theo trang, buffer pool, WAL, phục hồi sau sự cố, MVCC và mô hình client/server có xác thực, phân quyền. Phiên bản hiện tại dành cho thử nghiệm và phát triển, chưa sẵn sàng cho production.

Theo dõi lộ trình toàn hệ sinh thái tại [Checklist phát triển VDB](docs/ROADMAP.md) và tiến độ giao diện, lịch sử nghiệm thu tại [Checklist VDB Studio](studio/CHECKLIST.md).
