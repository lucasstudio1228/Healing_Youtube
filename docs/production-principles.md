# Nguyên tắc sản xuất nhạc — ưu tiên thời lượng, không lặp bài, bài cuối phát trọn

Áp dụng từ 2026-12-09 cho mọi project, kể cả project trong lô (Suno → Mix → Video → YouTube).

## 1. Ưu tiên thời lượng (Duration)

- **Duration** của Mix (phút) là con số chính. Số bài Suno cần tạo được **tự tính từ Duration**, không còn cố định 15 bài.
- Cách tính ước lượng:
  - Mỗi bài Suno dài khoảng **150 giây**.
  - Mỗi bài đóng góp cho mix khoảng `150 − crossfade − 3` giây (crossfade 5 s → 142 s).
  - Số bài = ⌈Duration × 60 ÷ 142⌉, tối đa 80 bài.

  | Duration mix | Số bài lẻ mới | Lượt Create (giữ cả 2 bài/lượt) |
  |---|---|---|
  | 45 phút | ~20 bài | 10 |
  | 60 phút (1 tiếng) | ~26 bài | 13 |
  | 120 phút | ~51 bài | 26 |

- Form tạo project hiển thị con số này ở ô **«Số bài (tự tính theo Duration)»**. Muốn đổi số bài thì đổi Duration.
  - Code liên quan: `tracks_for_duration` (backend) và `tracksForDuration` (giao diện).
- Bài lỗi hoặc thiếu bài: tool dùng **bài dư** trước, hết bài dư mới **Create bù**. Giới hạn là `max_replacement_creates`, mặc định 5 lượt. Tool không bao giờ tự mua credit.

## 2. Không lặp bài trong mix

- Mỗi bài trong mix là **1 bài lẻ mới**, chỉ xuất hiện **1 lần**.
  - Code: `generate_playlist(..., unique=True)` trong `backend/core_bridge.py`.
- Có đủ bài thì mix dừng ngay khi đạt Duration.
- Thiếu bài thì mix **ngắn hơn**, tool **không** lặp lại bài cũ để bù cho đủ.
- Hai bài của cùng một lượt Create không được xếp cạnh nhau.

## 3. Bài cuối luôn phát TRỌN VẸN — mọi thời lượng

Áp dụng từ 2026-12-10 cho **mọi Duration** (30, 45, 60, 120 phút…), không riêng 45 phút.

- Duration là thời lượng **tối thiểu**, không phải điểm cắt. Mix thêm bài cho tới khi tổng **vừa đạt** Duration, rồi để **bài cuối phát hết** (kết thúc tự nhiên của chính bài đó).
- Vì vậy bản mix thường **dài hơn Duration một chút**, tối đa khoảng 1 bài (vd. chọn 45' → mix 45–48'). Đây là kết quả đúng.
- **Không bao giờ** cắt ngang hay fade-out giữa bài để ép đúng số phút.
- **«Vá mix»** (thay bài lỗi sau rà soát track) cũng **không cắt**:
  - Bài thay dài hơn bài cũ → mix dài hơn bản cũ.
  - Bài thay ngắn hơn → mix ngắn hơn.
  - Trước 2026-12-10, vá mix cắt cứng đúng độ dài bản cũ nên bài cuối bị cụt. Lỗi này đã sửa.
- **Video theo độ dài nhạc**:
  - Khi ghép, video luôn dài đúng bằng bản mix.
  - Vá mix sau khi đã có `final.mp4`: nếu độ dài nhạc mới lệch video cũ quá 5 giây, tool **ghép lại video** theo nhạc mới. Nếu độ dài gần như không đổi, tool chỉ thay track âm thanh (nhanh).
- Code liên quan:
  - `render_mix(..., hard_cut=False)` là mặc định; tool không dùng `hard_cut=True`.
  - `run_patch_mix_job` trong `backend/core_bridge.py`.
  - `replace_final_audio` trong `backend/mix_patch.py`.

## 4. Bài ngắn (< 2 phút) — chỉ dùng khi buộc phải đủ thời lượng

Theo chuẩn, mỗi bài phải dài ít nhất **2 phút**. Suno luôn để Duration Auto, nên nhạc cụ như Harp hay thể loại bossa thường cho ra bài 80–117 s. Những bài này bị loại với lý do «Quá ngắn».

Tool chỉ dùng bài ngắn **đã tải về**, và chỉ khi có đủ cả 3 điều kiện sau:

1. Các bài hợp lệ (≥ 2 phút) cộng lại **chưa đủ** Duration của mix.
2. Đã **hết lượt Create bù**, hoặc người dùng bấm «Dùng N bài đã có → Mix tiếp».
3. Bài ngắn dài **≥ 60 giây**.

Khi đó tool lấy bài **dài nhất trước** và dừng ngay khi đủ Duration. Các bài này được ghi chú «Bài ngắn … dùng để ĐỦ thời lượng mix». Cách này **không tốn credit**.

Bước rà soát track sau mix vẫn đánh dấu những bài này là lỗi «quá ngắn». Nếu project bật «tự tạo lại bài lỗi», mỗi bản mix tool sẽ tạo lại tối đa 5 bài, và việc tạo lại **có tốn credit**. Muốn giữ nguyên bài ngắn để tiết kiệm credit thì tắt công tắc này trong phần rà soát track.

## 5. Đặt tên bài trước khi Create và file txt cho YouTube

- Khi lập lô Suno, **trước lượt Create đầu tiên**, tool đặt sẵn một tên **riêng** cho từng bài.
  - Tên do model AI đặt, bằng prompt tiếng Anh. Khi không có API hoặc API lỗi thì tool dùng bộ ghép tên có sẵn.
  - Tên đa dạng: cảnh nhỏ, nơi chốn, thời tiết, đồ vật. Không đánh số, không dùng chữ «Track» hay «Song».
- Tên không trùng nhau **trong project** và không trùng tên đã dùng ở **các project trước**. Sổ tên đã dùng nằm ở `data/track_titles_used.json`.
- Danh sách tên được ghi vào `<thư mục project>/tracklist_youtube.txt`.
- Bài tải về nhận tên theo thứ tự, lưu trong `suno_tracks/track_titles.json` (tên file WAV → tên bài). Create bù cần thêm tên thì tool tự đặt thêm, vẫn không trùng.
- **Sau khi Mix**, `tracklist_youtube.txt` được ghi lại kèm **mốc thời gian** theo đúng thứ tự mix, dạng `mm:ss Tên bài` hoặc `h:mm:ss Tên bài`.
  - File nằm ở thư mục project và thư mục output của bản mix.
  - «Vá mix» cũng ghi lại file này. Bài thay nhận đúng tên của bài bị thay (ghi vào `track_titles.json`).
- **Mô tả YouTube vẫn KHÔNG tự chèn tracklist** (quyết định 2026-10-07). File txt để bạn tự dán khi cần.

## 6. Tóm tắt luồng

```
Duration → số bài → đặt tên (txt) → Create Suno (giữ cả 2 bài/lượt)
→ tải WAV → bài lỗi: dùng bài dư / Create bù
→ đủ thời lượng? (thiếu + hết Create → bù bằng bài ngắn ≥60 s)
→ Mix KHÔNG lặp, bài cuối phát trọn (≥ Duration) → tracklist_youtube.txt có mốc
→ rà soát track (vá mix: không cắt, video ghép lại theo nhạc mới) → Video → YouTube nháp
```
