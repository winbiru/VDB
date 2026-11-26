# Đặc tả WAL v1 (C01)

Trạng thái: codec và validator chuỗi WAL thử nghiệm bằng V++ (src/storage/wal.vi); chưa triển khai durability. Snapshot `VDBPAGE1` v1.0 tiếp tục bất biến và không dùng WAL. Engine JSON hiện hành không dùng format này. Chỉ bật ghi production sau khi các gate C02–C06 đạt yêu cầu.

## Mô hình giao dịch và recovery

Chọn redo-only theo full page image, no-steal/no-force. Một writer giữ khóa độc quyền từ BEGIN đến lúc áp dụng giao dịch đã commit; phiên bản page chưa commit nằm trong buffer riêng của giao dịch. Không ghi page chưa commit xuống file data, kể cả khi buffer đầy. Nếu vượt quota, từ chối hoặc rollback giao dịch trước COMMIT. Cơ chế đọc đồng thời và snapshot visibility thuộc D; implementation đầu tiên khóa người đọc trong thời gian publish và recovery.

Mỗi giao dịch tạo tập after-image cuối cùng của tất cả page thay đổi, gồm heap, index, catalog, page allocation/free-list, overflow và superblock. Page ID chỉ xuất hiện một lần trong giao dịch. Mọi thay đổi DDL/DML được công bố chung một COMMIT. Page 0 phải xuất hiện cuối trong giao dịch có thay đổi data; có thể giữ nguyên catalog root nhưng phải phản ánh page count và free-list cuối cùng. Không shrink file trong v1; page không dùng được đưa vào free-list. Không tái sử dụng page được snapshot tham chiếu. ROLLBACK trước COMMIT chỉ bỏ buffer riêng; không cần undo trên đĩa.

Ghi BEGIN, PAGE_IMAGE, COMMIT theo thứ tự; mỗi record có LSN duy nhất. Sau khi toàn bộ WAL đến COMMIT đã sync thành công (kể cả metadata segment cần thiết), giao dịch được coi là committed và không được rollback. Chỉ trả thành công khi WAL bền vững và trạng thái committed đã được publish cho reader. Ghi page data sau WAL sync, superblock cuối. Nếu data write thất bại sau WAL sync, đóng quyền ghi và chạy recovery trước khi phục vụ tiếp. Client mất kết nối hoặc lỗi sau khi bắt đầu ghi COMMIT có kết quả chưa biết; không tự retry DML không idempotent. v1 chỉ có chế độ durable; buffer flush không được dùng để xác nhận COMMIT.

## Encoding và định danh

Tất cả số unsigned little-endian. LSN và transaction ID u64 được lưu dạng 8 byte; phép so sánh/tăng dùng byte carry hoặc integer 64 bit đã nghiệm thu. Không cho wrap; LSN 0 và transaction ID 0 dành riêng. LSN là số thứ tự record toàn WAL, tăng đúng 1 mỗi record, không reset khi rotation. Transaction ID là LSN của BEGIN. Database UUID 16 byte khác 0 được cấp khi tạo storage mutable; format superblock mutable phải có version mới và giữ UUID ổn định. Không dùng WAL có UUID khác data/manifest. Checkpoint manifest là nguồn xác định checkpoint đã công bố; checkpoint LSN trong superblock chỉ phản ánh checkpoint được biết tại thời điểm tạo page image, không dùng độc lập để bỏ qua WAL.

CRC-32/ISO-HDLC tính trên toàn header + payload với field CRC zero (cùng polynomial như storage page). Không dùng CRC thay cho xác thực nguồn hoặc chữ ký. Các trường reserved/flags phải bằng 0; từ chối version/type chưa hỗ trợ.

### Segment header (64 byte)

| Offset | Byte | Field |
| ---: | ---: | --- |
| 0 | 8 | Magic ASCII `VDBWAL01` |
| 8 | 2 | Major = 1 |
| 10 | 2 | Minor = 0 |
| 12 | 4 | Header size = 64 |
| 16 | 8 | Segment sequence, bắt đầu 1 |
| 24 | 8 | First LSN khác 0 |
| 32 | 16 | Database UUID |
| 48 | 8 | Previous segment sequence (0 khi sequence = 1) |
| 56 | 4 | CRC32 |
| 60 | 4 | Reserved |

Segment tối đa 64 MiB (67108864 byte), record không cắt qua segment. Tên canonical là số sequence 16 chữ số hex viết thường với đuôi `.wal`. Tạo header trong staging, sync file, rename nguyên tử và sync thư mục trước khi append; sync segment cũ trước rotation. Transaction được phép trải qua nhiều segment. Kiểm tra sequence/previous sequence, UUID, version, first LSN và LSN liên tiếp giữa các segment. Không mở một segment tùy ý để replay nếu thiếu manifest hoặc chuỗi bắt đầu được chỉ định.

### Record header (40 byte)

| Offset | Byte | Field |
| ---: | ---: | --- |
| 0 | 4 | Total length = 40 + payload length |
| 4 | 2 | Type (bảng dưới) |
| 6 | 2 | Flags = 0 |
| 8 | 8 | LSN |
| 16 | 8 | Transaction ID |
| 24 | 4 | Page ID (0 nếu không áp dụng) |
| 28 | 4 | Payload length |
| 32 | 4 | CRC32 |
| 36 | 4 | Reserved = 0 |

| Type | Payload | Ràng buộc |
| ---: | --- | --- |
| 1 BEGIN | Rỗng | txid = LSN, page ID = 0, chưa có giao dịch active |
| 2 PAGE_IMAGE | 4096 byte full page | txid active; page ID khớp image (superblock riêng); page CRC hợp lệ; page LSN bằng record LSN cho page khác 0 |
| 3 COMMIT | 16 byte: u64 BEGIN LSN, u32 image count, u32 final page count | txid active, page ID = 0; count, BEGIN LSN, superblock page count khớp; image count >= 1; mọi page ID < final page count |
| 4 ABORT | Rỗng | txid active, page ID = 0; bỏ toàn bộ pending images |
| 5 CHECKPOINT | 12 byte: u64 applied commit LSN, u32 data page count | txid = 0, page ID = 0; chỉ giữa các giao dịch; applied LSN không giảm, <= LSN trước record |

Giới hạn record 4136 byte. Transaction chỉ gồm một BEGIN, các PAGE_IMAGE và một COMMIT/ABORT; không interleave hai writer. Không có transaction rỗng trong WAL; lệnh chỉ đọc không ghi WAL. COMMIT không có after-image hợp lệ hoặc page 0 cuối bị từ chối. CHECKPOINT chỉ phát sinh sau khi các committed image tới applied commit LSN đã được ghi và sync data file. Page count không giảm trong v1, tối đa theo giới hạn storage đang áp dụng.

## Mutable superblock thử nghiệm

Giữ magic và bố cục 40 byte đầu của superblock snapshot, đổi major thành 2, minor 0. UUID database 16 byte khác 0 nằm tại offset 40–55; byte 56–4095 phải bằng 0. CRC32 tại offset 36 bao phủ cả page, bao gồm UUID. Trường LSN tại offset 28 là checkpoint LSN được biết tại thời điểm tạo image. Snapshot v1.0 và reader hiện tại tiếp tục từ chối version 2.0. Định dạng này mới có codec, chưa có engine ghi mutable.

## API codec và validator

- `wal compare`, `wal increment`: u64 little-endian chính xác, từ chối overflow.
- `wal segment header`, `wal read header`, `wal record`, `wal read record`: encode/decode canonical, CRC, type, version, reserved và kiểm tra page image.
- `wal superblock`, `wal read superblock`, `wal stamp page`: header mutable có UUID, gán LSN lên bản sao page và tính lại CRC.
- `VDB WAL Validator(uuid, previous, first, count, applied, quota=1024)` nhận baseline tường minh đã được caller xác minh. `scan(bytes, final=sai)` nhận segment hoàn chỉnh trong RAM, hỗ trợ giao dịch trải qua nhiều segment. Kết quả gồm batch after-image committed, pending txid, next LSN, page count, offset và cờ torn tail. Reader bị vô hiệu nếu có lỗi; caller phải bỏ kết quả của toàn chuỗi khi validation thất bại. Không dùng kết quả để replay trước khi xác minh toàn bộ chuỗi và manifest.
- Giới hạn hiện tại: quota theo số image pending, toàn segment và batch committed vẫn nằm trong RAM, kiểm tra page ID trùng bằng danh sách tuyến tính. Chưa có streaming file, manifest, checkpoint offset trong segment, append/sync, replay, cắt tail, retention hay kiểm tra liên kết catalog/index/heap sau recovery. Header segment thiếu byte bị từ chối. Không được sử dụng codec như bằng chứng COMMIT bền vững.

## Checkpoint và retention

Manifest checkpoint v1.0 là đúng 80 byte, little-endian. CRC32 ISO-HDLC tính trên toàn manifest với trường CRC bằng 0. Byte reserved phải bằng 0.

| Offset | Kích thước | Nội dung |
| --- | --- | --- |
| 0 | 8 | Magic `VDBCKP01` |
| 8 | 2 | Major 1 |
| 10 | 2 | Minor 0 |
| 12 | 4 | Kích thước 80 |
| 16 | 16 | UUID database |
| 32 | 8 | LSN record CHECKPOINT |
| 40 | 8 | LSN COMMIT đã áp dụng (0 nếu chưa có) |
| 48 | 8 | Sequence segment |
| 56 | 4 | Số page data |
| 60 | 4 | Byte offset record CHECKPOINT trong segment |
| 64 | 4 | CRC32 |
| 68 | 12 | Reserved |

`wal manifest` và `wal read manifest` kiểm tra layout, version, UUID, CRC, giới hạn page/offset và thứ tự LSN. `VDB WAL Validator.scan(bytes, final, manifest bytes)` hỗ trợ manifest trong lần scan đầu tiên. Caller khởi tạo validator với previous sequence của segment, checkpoint record LSN, page count và applied commit LSN lấy từ manifest. Validator xác minh header và đường biên record từ đầu segment đến offset, bao gồm CRC/LSN của record trước checkpoint, rồi đối chiếu record CHECKPOINT tại offset với manifest. Record trước checkpoint không được replay. Các segment kế tiếp dùng `scan` bình thường. Đây là codec và validation trong RAM, chưa có publish manifest hoặc fsync.

Giữ WAL từ checkpoint đang công bố cho tới khi checkpoint mới bền vững. Chặn writer trong checkpoint v1: áp dụng mọi commit còn pending, sync data file, append CHECKPOINT và sync WAL. Tạo manifest versioned mới chứa database UUID, checkpoint record LSN, applied commit LSN, data page count, segment sequence và byte offset của CHECKPOINT, CRC. Ghi staging, sync, rename nguyên tử, sync thư mục; chỉ sau đó mới được thu hồi segment hoàn toàn trước vị trí manifest. Không xóa segment chứa CHECKPOINT hoặc segment mà backup/PITR reader đang giữ. Không cần ghi lại superblock độc lập trong checkpoint. Manifest cũ hoặc mới đều dẫn tới recovery hợp lệ nếu crash tại các bước publish; checksum sai hoặc manifest mất không được tự suy đoán checkpoint mới.

## Startup recovery

1. Giữ khóa độc quyền database, không phục vụ SQL. Xác minh manifest và chuỗi WAL từ CHECKPOINT đã công bố. Reader recovery dùng raw I/O có giới hạn, vì data file có thể chưa khớp superblock trong khi áp dụng commit.
2. Đọc tuần tự record, kiểm tra header/length/CRC/type/version/LSN/txid/page image. Giữ after-images pending tới COMMIT. Với ABORT hoặc transaction chưa có COMMIT ở cuối chuỗi hợp lệ, bỏ pending. Không tự tạo COMMIT. Header/record thiếu byte tại EOF của segment cuối được coi là torn tail, bỏ từ ranh giới record hợp lệ cuối cùng; record đầy đủ sai CRC, gap LSN, lỗi ở segment trước cuối, hoặc metadata bất nhất là corruption và phải dừng. Chỉ cắt torn tail sau khi đã xác minh phần còn lại; lưu lỗi và vị trí. Khi cần hủy một transaction pending còn record hợp lệ, append ABORT mới sau khi phục hồi tail và sync, không tái sử dụng LSN đã công bố.
3. Replay mọi COMMIT sau checkpoint theo thứ tự LSN, kể cả giao dịch đã áp dụng một phần. Mở rộng file nếu cần, ghi full after-images, page 0 cuối. Không bỏ qua page chỉ vì LSN trên data lớn hơn; replay tuần tự toàn phần sau checkpoint bảo toàn kết quả cuối cùng, kể cả page ID được tái sử dụng. Chỉ dùng ảnh thuộc COMMIT đã kiểm chứng. Không sửa page hỏng ngoài tập có WAL image; khi không thể khôi phục, dừng và yêu cầu backup hợp lệ.
4. Sync data file, xác minh toàn bộ catalog/heap/index/free-list và file length. Tạo checkpoint mới theo quy trình trên. Recovery lặp lại sau crash phải cho cùng trạng thái logic. Chỉ mở database nếu toàn bộ gate thành công.

## Điểm tích hợp và gate

- B08/C03: transaction buffer quản lý mọi page dirty của DDL/DML, kiểm tra constraint và metadata trước COMMIT; cấp phát/reclaim cùng giao dịch, abort bỏ buffer. Không cho phép module heap/index tự ghi file data. Page cache chỉ flush bản committed sau WAL sync.
- C02/C04: cần random write không truncate, short I/O handling, fsync/fdatasync, sync directory, lock liên tiến trình và offset đủ rộng trong V++. Không thay sync bằng flush. Tách WAL append, commit publication và checkpoint, giữ metadata lỗi để phục hồi.
- C05/C06: fixture golden bytes, checksum/truncated record, gap LSN, UUID sai, record vượt segment, transaction dở dang, page image sai, duplicate page, lỗi disk-full và kill tại từng ranh giới ghi/sync/rename. Kiểm chứng mọi commit được ACK còn tồn tại, mọi giao dịch chưa có COMMIT bị loại bỏ, recovery lặp lại an toàn. C08 mở rộng manifest cho archiving/retention/PITR sau khi C02–C06 đạt gate.
