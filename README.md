# DamBTCT – Phần mềm tính dầm, cột, sàn bê tông cốt thép (miễn phí)

Tính dầm, cột, sàn BTCT theo **TCVN 5574:2018**, tải trọng sàn theo **TCVN 2737:2023**, ra khối lượng bê tông (m³),
cốt thép, ván khuôn.

## Chức năng
- **Quản lý cả công trình**: thông số chung (vật liệu, **số tầng, chiều cao tầng**) khai báo 1 lần; dán bảng từ Excel (Ctrl+V);
  tổng hợp khối lượng, chi phí toàn công trình.
- **Dầm (v0.4)**: mỗi dầm một dòng, chỉ nhập **chiều dài nhịp** (một số, vd `6`) và nội lực tính toán
  **M nhịp, M gối, Q** lấy từ ETABS/SAP. Không cần khai báo sàn, tường, tải trọng.
- **Cột**: bấm “Thêm cột (đủ các tầng)” → tự tạo dòng cho từng tầng theo số tầng, chiều cao tầng; điền N, Mx, My.
  Tự chọn tiết diện sơ bộ và gom tầng; uốn dọc (η); nén lệch tâm xiên quy đổi; thép đối xứng; đai, đai C.
- Dầm: thép dọc (chữ nhật, cốt kép), cốt đai, bề rộng vết nứt, độ võng (có nứt, từ biến); tự tăng tiết diện đến khi đạt.
- Bố trí thép chi tiết: chiều dài neo/nối theo TCVN 5574:2018, thép mũ cắt theo biểu đồ bao mômen,
  nối chồng thanh dài > 11,7 m, cốt giá khi h ≥ 700, cốt đai theo vùng; bản vẽ mặt dọc + mặt cắt; bảng thống kê thép.
- **Sàn (v0.7)**: mỗi ô sàn một dòng (L1, L2, số cạnh ngàm, hoạt tải); tự phân loại bản kê 4 cạnh / bản dầm /
  công-xôn; nội lực bản kê giải tấm đàn hồi bằng sai phân hữu hạn (kiểm chứng với lời giải Timoshenko);
  tự chọn chiều dày; thép 2 phương, thép mũ; kiểm tra cắt, nứt, võng; mặt bằng bố trí thép, thống kê thép.
- Khối lượng: bê tông, ván khuôn, cốt thép theo bảng thống kê (dầm, cột, sàn).
- Xuất Excel (kết quả, thống kê thép, tổng hợp khối lượng) và thuyết minh Word.
- Mở được file dự án cũ (v0.1–v0.3): phần mềm tự quy đổi tải cũ thành M, Q.

## Cài đặt (người dùng)
Tải `DamBTCT_Setup_x.y.z.exe` ở mục **Releases**, chạy và bấm Next. Nếu Windows báo
“Windows protected your PC”, bấm **More info → Run anyway** (phần mềm chưa có chữ ký số).

## Tự đóng gói trên Windows
Bấm đúp `build_windows.bat`. Script tự cài Python (nếu thiếu), thư viện, PyInstaller và Inno Setup,
rồi tạo `Output\DamBTCT_Setup_0.7.0.exe`. Chạy thử từ mã nguồn: `run_dev.bat`.

## Phát hành tự động
Đẩy mã lên GitHub, tạo tag `v0.7.0` → GitHub Actions (`.github/workflows/release.yml`) tự build bộ cài và
đính kèm vào Releases.

## Số liệu
- `dambtct/data/tcvn5574.json` – cường độ vật liệu, hệ số.
- `dambtct/data/tcvn2737.json` – hoạt tải, trọng lượng riêng, γf.
Cài đặt của người dùng được lưu ở `%USERPROFILE%\.dambtct\`.

## Lưu ý
Kết quả chỉ để tham khảo, phải được kỹ sư có chứng chỉ hành nghề kiểm tra. Giấy phép: MIT.
