# Đề xuất format binary storage v1 (B01)

Trạng thái: đặc tả thử nghiệm trước khi tích hợp. Catalog JSON v1 tiếp tục là format duy nhất engine mở. Chọn page 4096 byte ban đầu để căn theo block I/O phổ biến; benchmark 8192 byte trước khi khóa format release.

## Superblock (page 0)

Các trường unsigned little-endian. Số 64 bit lưu bằng 8 byte, không ép vào i32 V++.

| Offset | Byte | Nội dung |
| ---: | ---: | --- |
| 0 | 8 | Magic ASCII `VDBPAGE1` |
| 8 | 2 | Format major = 1 |
| 10 | 2 | Format minor = 0 |
| 12 | 4 | Page size = 4096 |
| 16 | 4 | Page count, bao gồm superblock |
| 20 | 4 | Catalog root page ID |
| 24 | 4 | Free-list head, 0 nếu rỗng |
| 28 | 8 | Checkpoint LSN, 0 trước WAL |
| 36 | 4 | CRC-32/ISO-HDLC của toàn page khi field CRC được zero |
| 40 | 4056 | Reserved = 0 |

Page ID là chỉ số page tính từ 0, offset = page ID × page size. 0 chỉ dùng cho superblock hoặc sentinel không có page. Trước khi có offset 64 bit, giới hạn file tối đa 2 GiB trừ 1 byte, tối đa 524287 page 4 KiB; từ chối mở rộng vượt giới hạn. Reader kiểm tra magic/version/page size, file length bội số page size, page count và CRC trước khi cấp phát dựa trên header. Không tự sửa checksum. Không tái sử dụng Page ID đang pin hoặc được snapshot tham chiếu.

## Data/index/free page

| Offset | Byte | Nội dung |
| ---: | ---: | --- |
| 0 | 4 | Page ID |
| 4 | 1 | Type: 1 catalog, 2 heap, 3 index internal, 4 index leaf, 5 overflow, 6 free |
| 5 | 1 | Flags (0 trong v1 thử nghiệm) |
| 6 | 2 | Slot count |
| 8 | 2 | Free lower (sau slot directory) |
| 10 | 2 | Free upper (trước payload) |
| 12 | 4 | Next page ID hoặc 0 |
| 16 | 8 | Page LSN |
| 24 | 4 | CRC-32/ISO-HDLC, field checksum zero khi tính |
| 28 | 4 | Reserved = 0 |

Slotted heap/catalog page: slot 8 byte gồm payload offset u16, length u16, generation u32. Directory tăng từ offset 32, payload cấp phát từ cuối page. Free slot length = 0; generation tăng khi reuse, giới hạn 2147483647 ở runtime i32; slot đã đạt giới hạn không được tái sử dụng. Record ID là `(page_id, slot_id, generation)`; compaction có thể di chuyển payload mà không đổi record ID. Kiểm tra slot range, overlap, page ID, free lower ≤ upper ≤ page size và CRC. Overflow chain phải có giới hạn, tổng chiều dài khớp record, từ chối cycle. Chi tiết index keys và catalog record layout thuộc B05–B07 trước khi ghi dữ liệu thật.

Overflow page type 5: slot count = 0, trường u16 offset 8 là số byte payload (1..4064), offset 10 = 0. Payload liên tục bắt đầu tại offset 32; phần cuối không sử dụng bằng 0. Next page ID ở offset 12, 0 kết thúc. Reader nhận root page ID và tổng chiều dài đã biết (tối đa 1 MiB), kiểm tra checksum, ID, cycle, độ dài và yêu cầu mỗi page không cuối chứa đủ 4064 byte.

Heap/catalog record envelope thử nghiệm: byte đầu là tag 0 (inline) hoặc 1 (overflow). Inline chứa trực tiếp 1..4055 byte record sau tag. Overflow chứa đúng 9 byte: tag, u32 LE root page ID khác 0, u32 LE tổng số byte record (4056..1048576). Reader giải tham chiếu overflow, xác minh độ dài và checksum. Các test slotted page cấp thấp vẫn có thể dùng payload tùy ý.

Free page type 6: chỉ chứa page ID, type, next page ID và CRC tại các offset chuẩn; mọi byte khác bằng 0. Next = 0 kết thúc danh sách; không tự trỏ. Reader có thể kiểm tra free-list bắt đầu từ superblock, từ chối page ngoài file, root catalog, page sai loại và cycle với bộ nhớ O(1). Chưa cấp phát/tái sử dụng free page: cần quy tắc bảo toàn generation/RID khi tái sử dụng cả page, cập nhật superblock và WAL trước khi bật ghi.

Update cùng page giữ slot/generation, compact payload và từ chối nếu record không vừa; lỗi không thay đổi page đầu vào. Scan trả về slot, generation và payload của mỗi record còn sống theo thứ tự slot.

## Scalar encoding

Mỗi scalar có type tag 1 byte, không phụ thuộc JSON. Tag 0 NULL (0 byte payload), 1 INT (i32 two's complement LE), 2 REAL (IEEE-754 binary64 LE, chỉ finite), 3 BOOLEAN (1 byte 0/1), 4 TEXT/VARCHAR (u32 LE byte length, UTF-8 strict). VARCHAR limit theo schema, không theo byte length. Giới hạn thử nghiệm chuỗi/record scalar 1 MiB; overflow chain cần thiết khi lớn hơn một page. Decoder từ chối tag lạ, byte ngoài 0..255, truncated field, invalid UTF-8, boolean ngoài 0/1, nonfinite REAL và độ dài vượt giới hạn. INT/REAL và BOOLEAN cần schema-directed normalization khi migration để duy trì SQL semantics.

## Heap row record (thử nghiệm)

Row bắt đầu bằng u16 LE số cột (1..65535), theo sau là các scalar theo thứ tự schema. Tổng record tối đa 1 MiB. Codec dùng kiểm tra kiểu/NOT NULL/VARCHAR hiện có của engine, yêu cầu tag khớp kiểu SQL (NULL dùng tag 0), chuẩn hóa REAL và BOOLEAN, từ chối thiếu/thừa cột và byte dư. Schema phải được xác định trước khi giải mã; snapshot nhiều bảng xác định schema qua các object column thuộc table ID.

## Heap snapshot một bảng (thử nghiệm)

`VDB Heap Builder(stage path,columns)` ghi file staging riêng, bắt đầu từ superblock chưa hợp lệ. Các row inline được đóng gói theo thứ tự append; row overflow dùng heap page riêng và các overflow page liên tiếp ngay sau đó. Heap page liên kết tới heap page kế tiếp theo ID tăng nghiêm ngặt, bỏ qua overflow page, hoặc 0 nếu kết thúc. Root heap mặc định là page 1; catalog root và free-list head bằng 0. Bảng rỗng có một heap page rỗng. Builder trả RID cho mỗi row và chỉ giữ page đang xây dựng cùng tối đa một row overflow. `finish()` ghi page cuối, seek về đầu và thay superblock bằng header hợp lệ chứa tổng page count. Caller phải cung cấp schema, đường dẫn staging riêng và chịu trách nhiệm xóa file thất bại; mode ghi sẽ truncate file nếu đã tồn tại.

`VDB Heap Cursor(reader,columns,root)` đọc lần lượt heap page và row, trả RID cùng giá trị theo schema; EOF trả NULL. Lookup ngẫu nhiên dùng `reader.read record(page,slot,generation)` và row decoder. Cursor giữ dữ liệu của một heap page cùng row đang giải mã, bên cạnh cache reader. Kiểm tra page type, link tăng nghiêm ngặt, giới hạn file, checksum và overflow. Chưa có prefetch, kiểm tra toàn bộ page reachability, reclaim/relocation, index hoặc fsync. File snapshot chỉ dùng cho thử nghiệm offline; không thay thế catalog JSON hiện hành.

## Catalog object record (thử nghiệm B05)

Metadata record version 1 có header 10 byte: u8 version = 1, u8 kind (1 database, 2 table, 3 column, 4 index, 5 foreign key, 6 view), i32 LE object ID dương, i32 LE parent ID không âm. Database có parent = 0; các object khác có parent khác 0 và khác object ID. ID logic độc lập với page ID; khi tích hợp catalog, database chứa table/view, table chứa column/index/foreign key. ID cấp một lần, giữ nguyên khi rename/relocate; không được tái sử dụng ID đã xóa. Codec hiện nhận ID từ caller; snapshot ban đầu cấp ID liên tiếp theo thứ tự nguồn và kiểm tra parent xuất hiện trước child, đúng loại. Allocator bền vững cho DDL chưa triển khai.

Body là map với key TEXT UTF-8, encode theo thứ tự key đã sắp xếp. Scalar tag 0..4 dùng chung scalar codec; tag 5 (list) và 6 (map) theo sau bởi i32 LE số phần tử không âm, rồi các value hoặc cặp TEXT key/value tương ứng. Map từ chối key trùng; decoder kiểm tra tag, chiều dài, số phần tử, giới hạn nesting 32 và byte dư. Metadata record tối đa 1 MiB, có thể chứa cấu trúc lồng như AST của view.

## Snapshot nhiều bảng và migration offline (thử nghiệm B05/B13/B14)

Các heap chain được ghi trước, catalog chain type 1 được ghi cuối. Superblock lưu root catalog khác 0. Mỗi bảng có một heap root riêng, kể cả bảng rỗng. Database record chứa tên; table record chứa tên, heap root và row count. Column và foreign key giữ metadata nguồn; index giữ tên, danh sách cột và cờ unique; view giữ schema và AST truy vấn. Các node index và thống kê JSON là dữ liệu dẫn xuất cần xây lại. Object ID được cấp liên tiếp khi chuyển đổi, chưa có allocator bền vững khi thực thi DDL.

Các thao tác offline từ mã nguồn:

```sh
python3 distribution/migrate-binary.py source.json destination.vdb
python3 distribution/migrate-binary.py --verify destination.vdb
python3 distribution/migrate-binary.py --backup destination.vdb backup.vdb
python3 distribution/migrate-binary.py --copy backup.vdb recovered.vdb
python3 distribution/migrate-binary.py --restore recovered.vdb restored.json
```

Converter khóa đường dẫn nguồn và đích theo quy ước CLI, kiểm tra catalog JSON v1 và constraint bằng engine hiện có, ghi staging trong thư mục đích. Migration mở lại staging, đối chiếu metadata và row theo byte canonical. Restore đọc metadata, khôi phục heap và schema, tái tạo index và kiểm tra lại catalog JSON đã ghi. Cấu trúc snapshot bất biến yêu cầu tất cả extent heap nối tiếp nhau từ page 1 đến catalog root; catalog extent kết thúc đúng EOF. Mỗi slotted page phải liên kết tới page tiếp theo sau vùng overflow thuộc nó. Từ chối page bị bỏ qua, dùng chung, liên kết vượt extent, slot đã xóa, generation khác 1, free-list và LSN khác 0. Mỗi page đều được kiểm tra CRC trong quá trình đọc toàn bộ snapshot.

`--verify` dựng catalog JSON kiểm tra trong staging riêng và không công bố file. `--copy` (alias `--backup`) sao chép nguyên byte vào staging, xác minh bản sao trước khi công bố, đối chiếu SHA-256 với nguồn; hai chế độ báo số page, bảng, row, object và SHA-256. Mọi file đích được tạo bằng hard link cùng filesystem sau khi xác minh, không ghi đè file đã có. Nguồn được giữ nguyên. Chỉ kiểm tra dung lượng tối thiểu cho migration và dung lượng binary cho copy; staging JSON và bộ nhớ cần bổ sung theo kích thước catalog, chưa fsync. Không dùng công cụ này cho dữ liệu production; CLI SQL/backup/restore hiện hành vẫn hỗ trợ JSON, nhận diện và từ chối binary version 1.0 hoặc header/version binary không hỗ trợ. Việc khôi phục binary về JSON thực hiện bằng lệnh offline ở trên.


## B+ tree node thử nghiệm (B07)

Codec `src/storage/index_page.vi` sử dụng slotted page type 3 (internal) và 4 (leaf), cùng header, CRC32 và directory với heap/catalog. Mỗi slot chứa một khóa composite theo `row encode` (schema cột index theo thứ tự khai báo), sau đó i32 LE page ID. Internal chứa page ID của child với khóa tối đa của child; leaf chứa RID gồm page ID, i32 LE slot ID và i32 LE generation. Entry tối đa 4056 byte, không có overflow cho key. Internal không có sibling link; leaf dùng trường next của header (0 nếu cuối). Leaf rỗng hợp lệ khi next = 0; internal phải có ít nhất một entry.

Các node bất biến dùng generation của slot bằng 1, LSN bằng 0, không có slot đã xóa. Khóa sắp tăng theo thứ tự SQL hiện hành (NULL trước giá trị khác NULL); RID tăng từ điển trong nhóm khóa trùng. Unique kiểm tra trùng khóa không NULL trong cùng leaf, cho phép trùng khi có thành phần NULL. Internal cho phép các child có khóa tối đa bằng nhau nhưng không lặp child ID hoặc tự trỏ. `index lower bound` tìm vị trí đầu tiên >= hoặc > tiền tố khóa. Chưa kiểm tra quan hệ child/leaf giữa các page, uniqueness xuyên page, RID tồn tại, split/merge hay ghi cây vào catalog. Codec này chưa được dùng trong snapshot v1.0; không thay đổi layout hoặc version snapshot hiện hành.

`src/storage/index_tree.vi` bổ sung builder offline cho file index độc lập, sử dụng superblock page v1 với root là index root (không phải catalog root). Caller cấp staging riêng, schema và danh sách entry đã sắp theo key/RID. Builder chuẩn hóa key theo schema, kiểm tra thứ tự/unique toàn bộ, chia nhóm theo dung lượng thực, giới hạn leaf entry 2024 byte để mỗi internal page chứa được ít nhất hai child; ghi leaf trước, internal theo từng tầng và root cuối. Header chỉ hợp lệ sau finish. File này dùng nội bộ thử nghiệm, không được mở như catalog bằng CLI hay migration snapshot v1.0. Không có schema hoặc heap trong file index độc lập; RID tham chiếu do caller cung cấp.

`VDB Index Reader(path,columns,unique,capacity)` xác minh toàn cây khi mở: CRC, root cuối file, mọi page reachable đúng một lần, child ID nhỏ hơn parent, khóa tối đa child khớp separator, leaf cùng độ sâu, liên kết leaf liên tiếp, thứ tự/unique xuyên page và không có node rỗng ngoài root leaf. `range(lower,upper,lower exclusive,upper exclusive)` tìm từ root theo prefix, duyệt leaf liên tiếp, trả danh sách RID/key; prefix rỗng là không giới hạn. Cần schema ngoài file để chuẩn hóa prefix. `verify()` trả số entry và chiều cao. Builder giữ input/entry chuẩn hóa và descriptor tầng trong RAM; range giữ toàn bộ kết quả, không có cursor streaming hay benchmark lớn. Chưa có split/merge động, liên kết với heap/catalog, kiểm tra RID tồn tại, lưu schema index hoặc durability.

## I/O và durability gate

Reader snapshot bất biến có cache LRU tùy chọn (`VDB Page Reader(path,capacity)`), mặc định 0 và tối đa 1024 page. Cache lưu bản sao byte riêng, trả bản sao cho caller, báo số page, hit, miss và eviction; đóng reader giải phóng cache. Mỗi lần đọc vẫn xác minh checksum/loại page ở API tương ứng. Giới hạn theo số page, chưa đo RAM thực tế của biểu diễn list V++; chưa có dirty page, pin/latch hoặc đồng bộ đa luồng.

SQL vẫn dùng JSON. V++ pin b046ae3 đã có raw open đọc/ghi không truncate, random-write, fsync, directory sync, exclusive lock và hardlink no-clobber, fixture native PASS trên macOS ARM64. Offset i32 giới hạn file khoảng 2 GiB; cần mở rộng và nghiệm thu CI trước production. Buffer flush chỉ đẩy dữ liệu tới OS, không xác nhận durability. Cần triển khai WAL trước khi bật ghi in-place, kiểm tra checksum khi đọc và áp dụng log-before-data. Backup/restore chỉ được công bố khi có kiểm thử crash, torn write và reopen.

### Giao dịch page mutable thử nghiệm

`VDB Page Transaction` trong `src/storage/page_transaction.vi` giữ các ảnh page riêng tư, giới hạn tối đa 1024 ảnh kể cả superblock. Cấp phát, cập nhật slot, liên kết, reclaim và cập nhật root thực hiện trong bộ đệm; rollback không ghi data file. Đọc trong transaction trả bản sao độc lập. Khi commit, kiểm tra lại extent và superblock ban đầu, xác minh free-list không có chu trình và chuyển toàn bộ batch tới WAL writer. Transaction bị đóng khi bắt đầu công bố commit; nếu có lỗi phải recovery trước khi retry.

Heap/catalog page chỉ cấp phát bằng cách mở rộng file, không tái sử dụng page ID đã reclaim cho hai loại này: RID hiện chưa có page incarnation, tái sử dụng toàn page có thể hồi sinh RID cũ. Index/overflow page được phép lấy từ free-list. Reclaim từ chối catalog root, free page và heap/catalog page còn record sống; caller phải tháo mọi tham chiếu đến page trước khi reclaim. Owner mutable giữ khóa độc quyền và giới hạn một transaction hoạt động; chưa kiểm tra toàn bộ graph hoặc tích hợp transaction manager SQL.

Fixture native `tests/storage_transaction.vi` PASS trên macOS ARM64 với V++ b046ae3 (log `build/roadmap-page-transaction.log`), gồm private allocation, free-list reuse, rollback giữ nguyên bytes/extent, quota, reopen sau WAL commit và từ chối cycle.

`VDB WAL Database` điều phối transaction page, replay lúc mở lại và checkpoint tường minh trong thư mục riêng được khởi tạo bằng `wal create database(directory,uuid)`. Định dạng v2, WAL/checkpoint và quy tắc sửa đuôi log được mô tả trong [WAL_FORMAT.md](WAL_FORMAT.md). Gate owner và sửa torn tail/ABORT đã PASS trên macOS ARM64. Chưa thay đổi đường dẫn SQL production hoặc format snapshot v1.
