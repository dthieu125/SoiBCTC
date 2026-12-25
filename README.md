# Ứng dụng phân tích báo cáo tài chính công ty niêm yết

Nhập mã chứng khoán hoặc tên công ty, chọn số quý, ứng dụng tự tải báo cáo tài chính theo quý từ mạng và đưa ra nhận định bằng tiếng Việt: công ty lãi hay lỗ, tăng trưởng hay suy giảm, nợ và dòng tiền ra sao, xu hướng các quý tới. Có bài học 5 bước, ví dụ minh họa theo số liệu thật của từng công ty, so sánh cùng ngành và giữa 2-3 mã.

## Chạy ứng dụng

Cách nhanh trên Windows: bấm đúp `run_app.bat` (tự tạo môi trường, cài thư viện, mở trình duyệt).

Hoặc chạy thủ công:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Chạy bộ kiểm thử offline (không cần mạng):

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

## Chức năng

### Phân tích báo cáo

- Tìm công ty theo mã (`FPT`) hoặc tên (`Hòa Phát`, `Vinamilk`), không phân biệt dấu.
- Tải báo cáo hợp nhất theo quý: kết quả kinh doanh, cân đối kế toán, lưu chuyển tiền tệ (4 đến 32 quý do người dùng chọn).
- Tính các chỉ số theo từng quý và theo 4 quý gần nhất (TTM): biên lợi nhuận, ROE, ROA, tăng trưởng so cùng kỳ, thanh toán, nợ, vòng quay vốn lưu động, dòng tiền tự do...
- Nhận định tự động: lãi/lỗ, xu hướng, điểm mạnh, rủi ro, việc cần theo dõi, điểm sức khỏe tài chính (0-100).
- Hỗ trợ doanh nghiệp thông thường, ngân hàng (NIM, CIR, nợ xấu, tín dụng), công ty chứng khoán và bảo hiểm.

### Học theo số liệu thật

- **Ví dụ sống trong cửa sổ giải thích**: mở "Giải thích" của một chỉ số thấy luôn ví dụ áp lên công ty đang xem (ví dụ: "Ví dụ với FPT: ROE 27,3% - cứ 100 đồng vốn cổ đông tạo ra 27,3 đồng lãi/năm").
- **"Vì sao điểm này như vậy?"**: xem từng nhóm điểm dựa trên chỉ số nào và ngưỡng nào (mốc 0 điểm / mốc 100 điểm của từng thành phần).
- **Bài học 5 bước + chế độ "đọc cùng tôi"**: đi từng bước qua báo cáo của chính công ty đang xem (lãi hay lỗ → doanh thu → biên lợi nhuận → nợ / nợ xấu với ngân hàng → dòng tiền / huy động).
- **Bài kiểm tra nhanh**: 3-8 câu trắc nghiệm tạo riêng từ số liệu của chính công ty đang xem, có giải thích từng câu.
- **Từ điển liên kết qua lại**: trong cửa sổ giải thích, các thuật ngữ liên quan bấm được để xem nghĩa ngay.

### Độ tin cậy và so sánh

- **So sánh cùng ngành**: trung vị, khoảng 25%-75% và vị trí xếp hạng trong nhóm ngành ICB cấp 2 — biết được công ty đang "cao/thấp hơn mặt bằng ngành" thay vì bị chấm bằng ngưỡng chung.
- **So sánh 2-3 mã cạnh nhau**: bảng chỉ số cốt lõi, đánh dấu mã tốt nhất trong nhóm ở từng chỉ tiêu.
- **Cảnh báo chất lượng dữ liệu**: báo khi thiếu chỉ tiêu quan trọng, bảng cân đối lệch, biến động số bất thường, hoặc báo cáo đã công bố quá lâu.
- **Giá cổ phiếu ~1 năm, đỉnh/đáy 52 tuần, vốn hóa, tỷ suất cổ tức** và ngày công bố báo cáo.
- **Danh sách theo dõi** (lưu tệp `watchlist.json`) mở lại nhanh các mã hay xem.
- **Giới hạn tốc độ tự động**: mọi lệnh gọi API được giãn cách và chặn trên ~90 lệnh/phút để không gây tải cho nguồn dữ liệu công khai; khi so sánh nhiều mã ứng dụng có ghi chú rõ.

### Xuất dữ liệu

- Báo cáo phân tích: **Markdown**, **PDF** (dùng fpdf2 + phông Noto Sans đi kèm trong `assets/fonts`, hỗ trợ tiếng Việt trên cả Windows lẫn Linux) và Excel số liệu.

## Triển khai trực tuyến (Streamlit Community Cloud)

Ứng dụng đã sẵn sàng để chạy trên [Streamlit Community Cloud](https://share.streamlit.io) (miễn phí, dùng cho mục đích cá nhân):

1. Đăng nhập https://share.streamlit.io bằng tài khoản GitHub.
2. Bấm **Create app** → **Yup, I have an app**.
3. Điền: Repository `dthieu125/SoiBCTC`, Branch `main`, Main file path `app.py` (có thể chọn subdomain dễ nhớ, ví dụ `soibctc`).
4. Bấm **Deploy**. Sau vài phút ứng dụng có địa chỉ dạng `https://soibctc.streamlit.app` — mở được trên máy tính và trình duyệt điện thoại.

Sau khi deploy, mỗi lần push code lên nhánh `main`, Cloud sẽ tự cập nhật lại ứng dụng (không cần thao tác gì thêm).

Lưu ý khi chạy trên Cloud:
- `.cache/` và `watchlist.json` chỉ là bộ nhớ tạm trên máy chủ Cloud, sẽ mất khi ứng dụng khởi động lại / deploy lại; dữ liệu báo cáo tài chính vẫn được tải lại từ mạng khi cần.
- Ứng dụng miễn phí có thể tự "ngủ" sau một thời gian không truy cập; lần mở sau sẽ mất khoảng 30 giây để đánh thức.
- Không cần khai báo secrets vì ứng dụng không dùng khoá API riêng.

### Phương án dự phòng: Render (miễn phí)

Repo có sẵn `render.yaml` để chạy thêm một bản dự phòng trên [Render](https://render.com) (dùng khi Streamlit Community Cloud gặp sự cố):

1. Đăng ký / đăng nhập https://dashboard.render.com bằng tài khoản GitHub.
2. Bấm **New** → **Blueprint** → chọn repo `dthieu125/SoiBCTC` → **Apply**.
3. Render tự đọc `render.yaml`, cài `requirements.txt` và chạy app tại `https://soibctc.onrender.com` (nếu tên bị trùng có thể đổi `name` trong `render.yaml`).
4. Mỗi lần push lên `main`, Render cũng tự deploy lại.

Giới hạn gói free của Render: 0.1 CPU / 512 MB RAM, 750 giờ/tháng, tự ngủ sau 15 phút không truy cập (đánh thức khoảng 1 phút), ổ đĩa tạm thời (mất `.cache/`, `watchlist.json` khi ngủ/deploy lại).

Lưu ý: **GitHub Pages** và **Cloudflare Pages/Workers** không chạy được Streamlit vì chỉ host nội dung tĩnh / hàm JavaScript, không có máy chủ Python chạy lâu dài với WebSocket. **Hugging Face Spaces** hiện yêu cầu gói trả phí cho Space có compute (Docker/Gradio), nên không phải lựa chọn dự phòng miễn phí.

## Cấu trúc

| Tệp | Vai trò |
|---|---|
| `app.py` | Giao diện Streamlit |
| `fa/data_source.py` | Tải dữ liệu, tìm công ty, cache đĩa (`.cache`, 6 giờ), giới hạn tốc độ, tự báo lỗi khi API đổi cấu trúc |
| `fa/metrics.py` | Chuẩn hóa số liệu, tính chỉ số, cảnh báo chất lượng dữ liệu |
| `fa/analysis.py` | Quy tắc nhận định, chấm điểm (kèm chi tiết ngưỡng từng nhóm), triển vọng |
| `fa/glossary.py` | Phụ lục giải thích chỉ số + liên kết qua lại giữa thuật ngữ |
| `fa/examples.py` | Ví dụ minh họa từng thuật ngữ theo số liệu thật của công ty đang xem |
| `fa/lessons.py` | Bài học 5 bước + chế độ "đọc cùng tôi" |
| `fa/quiz.py` | Bài kiểm tra trắc nghiệm theo công ty đang xem |
| `fa/peers.py` | So sánh với trung vị công ty cùng ngành |
| `fa/compare.py` | So sánh 2-3 mã cạnh nhau |
| `fa/watchlist.py` | Danh sách theo dõi (tệp `watchlist.json`) |
| `fa/pdf_export.py` | Xuất PDF (fpdf2 + phông Noto Sans trong `assets/fonts`, dự phòng phông hệ thống) |
| `fa/report.py` | Xuất Markdown và Excel |
| `tests/` | Bộ kiểm thử offline (unittest, không cần mạng): chỉ số, nhận định, quiz, so sánh, tầng dữ liệu với HTTP mô phỏng, PDF, và khởi chạy app qua Streamlit AppTest |

## Lưu ý

- Thư viện `vnstock` hiện bị PyPI cách ly (không cài được bằng pip), nên ứng dụng gọi trực tiếp API công khai của Vietcap IQ (báo cáo tài chính) và KB Securities (danh sách công ty). Đây là các endpoint không có tài liệu chính thức, có thể thay đổi; ứng dụng đã có cơ chế phát hiện cấu trúc phản hồi bất thường và báo lỗi rõ. Chỉ nên dùng cho mục đích cá nhân, nghiên cứu.
- Nhận định dựa trên quy tắc và ngưỡng chung; phần so sánh cùng ngành giúp giảm bớt khía cạnh "mọi ngành một ngưỡng", nhưng vẫn không thay thế việc đọc báo cáo gốc. Không phải khuyến nghị đầu tư.
