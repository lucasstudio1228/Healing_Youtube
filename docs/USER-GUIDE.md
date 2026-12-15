# Hướng dẫn sử dụng

Áp dụng cho cả Windows và macOS.

Chưa cài tool? Xem trước:
- [INSTALL-windows.md](INSTALL-windows.md)
- [INSTALL-macos.md](INSTALL-macos.md)

```
 Suno (nhạc WAV) ─► Rà soát bài (QC) ─► Mix 1 bản dài ─► Ảnh + Clip AI ─► Ghép final.mp4
                                                              │
                                    Thumbnail ◄───────────────┘
                                        │
                                        ▼
                         YouTube: BẢN NHÁP video dài + Short
```

---

## 1. Cấu hình lần đầu

Mở tool, bấm **⚙️** (Global Settings) ở góc trên.

### 1.1 API AI (khuyến nghị)

Nhập **API key** của dịch vụ tương thích OpenAI, cùng **Base URL** và **Model** nếu dùng nhà cung cấp khác OpenAI. Bấm **Test** để kiểm tra.

API này dùng để: nghĩ ý tưởng, dịch mô tả sang tiếng Anh, viết tiêu đề/mô tả YouTube, viết prompt.

> Key được lưu trong `data/app.db` trên máy bạn (hoặc trong file `.env`: `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `OPENAI_MODEL`).

### 1.2 Kênh YouTube (cần nếu đăng YouTube)

Tool đăng YouTube qua **GPMLogin**, mỗi kênh dùng một profile riêng:
1. Mở GPMLogin, bật **Local API** (mặc định `http://localhost:9495`).
2. Tạo một profile cho mỗi kênh, mở profile và **tự đăng nhập** YouTube Studio của kênh đó.
3. Trong ⚙️ → mục YouTube:
   - bấm **➕ Thêm kênh mới**;
   - nhập tên kênh, chọn profile GPMLogin;
   - chọn **phong cách hình ảnh** của kênh (có sẵn hoặc ✍️ tự nhập).

> Kênh mới phải bật **tính năng trung cấp** trong YouTube Studio (xác minh số điện thoại) để đặt được tiêu đề/thumbnail tuỳ chỉnh và tải video > 15 phút. Việc xác minh **bạn tự làm**.

### 1.3 Muse.ai — tạo ảnh & clip (mặc định)

1. Tạo một profile GPMLogin, **tự đăng nhập** muse.ai trong profile đó.
2. Chép file [`video_overrides.example.json`](video_overrides.example.json) thành `data/video_overrides.json`.
3. Điền UUID profile vào ô `muse_gpm_profile_id`.

Không dùng Muse? Thêm `"clip_engine": "gemini"` vào file đó → tool dùng **Gemini** (cần tài khoản Google tự đăng nhập; Gemini giới hạn số video/ngày).

### 1.4 Thumbnail

Trong ⚙️ → **Thumbnail AI** có 3 cách, tool thử lần lượt:

| Cách | Cách dùng | Chi phí |
|---|---|---|
| **ChatGPT web** (mặc định) | Bấm nút mở cửa sổ ChatGPT rồi **tự đăng nhập** một lần. | Theo gói ChatGPT của bạn |
| **API ảnh** (tuỳ chọn) | Bật + nhập key/model. | Tính phí theo nhà cung cấp |
| **Dựng chữ cục bộ** (PIL) | Luôn có sẵn làm dự phòng. | Miễn phí |

### 1.5 Suno

Lần đầu tạo nhạc, tool mở cửa sổ trình duyệt Suno (Cốc Cốc nếu có, không thì Chromium). Bạn **tự đăng nhập** Suno trong cửa sổ đó; phiên đăng nhập được giữ cho các lần sau.

Lưu ý:
- Tool tải **WAV qua Suno Studio**.
- Tool **không tự mua** credit hay gói tải.
- Nếu Suno hiện **«Verify you are human»**: tool hiện popup + kêu bíp và chờ — **bạn tự xác minh** rồi tool chạy tiếp.

---

## 2. Tạo một video (project)

Vào trang **Projects** → **➕ New Project**, chọn các mục sau.

**Nhạc**

| Mục | Ý nghĩa |
|---|---|
| **Tên / ý tưởng** | Gõ tiếng Việt cũng được — tool tự dịch sang tiếng Anh khi gửi cho AI. |
| **Kênh** | Kênh YouTube sẽ nhận bản nháp. Kênh nào cũng nhận được nhạc cụ / thể loại nào. |
| **Nhạc cụ chính, thể loại** | Ví dụ: Flute, Piano, Guitar, Zither, Singing bowl… / Meditation, Lofi, Cafe jazz… |
| **Phối khí** | **Single** (1 nhạc cụ) · **Rotate** (mỗi lượt Create đổi nhạc cụ) · **Orchestral** (dàn nhạc) |
| **BPM** | Chậm / bình thường / nhanh hoặc tự động. |
| **Style / Exclude Styles** | Từ khoá Suno bắt buộc có / cần tránh. |
| **Thông số Suno** | Model, số bài, thời lượng mỗi bài (phút), sample rate / bit depth. |

**Hình ảnh / video**

| Mục | Ý nghĩa |
|---|---|
| **Nguồn video** | **AI** · **Tự quay** (chọn file / thư mục) · **Trộn** cả hai |
| **Nhân vật** | Nhân vật + thú cưng, hoặc **chỉ cảnh vật** |
| **Intro** | Thumbnail động, hoặc chữ |
| **Độ mượt / slow-motion** | Mặc định «Không can thiệp» (giữ fps gốc) |

**Chế độ chạy**

| Nút | Tool làm gì |
|---|---|
| **✨ Tạo & FULL AUTO** | Suno → QC → Mix → Ảnh → Clip → Ghép → Thumbnail → nháp YouTube → Short |
| **🎵 Tạo & AUTO AUDIO** | Suno → QC → Mix rồi dừng |
| **Không tự chạy** | Bạn bấm từng bước trong trang project |

**Duration quyết định số bài:** chọn Duration mix (vd 60 phút) → tool tự tính số bài lẻ MỚI cần tạo (~26 bài), mix KHÔNG lặp bài, tên từng bài được đặt sẵn trước khi Create và ghi vào `tracklist_youtube.txt` trong thư mục project (sau Mix có thêm mốc thời gian — tiện dán lên YouTube). Duration là thời lượng TỐI THIỂU: bài cuối luôn phát trọn, nên mix thường dài hơn Duration một chút (vd 45' → 45–48'), kể cả sau «Vá mix». Chi tiết: [production-principles.md](production-principles.md).

Trạng thái 7 bước hiện ngay trên thẻ project. Thanh tác vụ cho biết việc đang chạy.

### Các bước trong trang project

1. **Suno** — `▶ Start` để tạo nhạc. AI Music Producer viết prompt; mỗi lượt Create ra 2 bài, tool chọn bài đúng nhạc cụ hơn (hoặc giữ cả 2).
2. **Tracks + QC** — mỗi bài được chấm màu:
   - 🟢 đạt
   - 🟡 cần nghe lại
   - 🔴 lỗi

   Bài 🔴 bị **loại** và tool tạo bài **mới bằng prompt mới**. Bạn nghe thấy ổn thì bấm **✓ Ổn** để giữ bài.
3. **Mix** — chọn thời lượng (ví dụ 120 phút). Tool master từng bài (−16 LUFS), cân bằng âm lượng, crossfade, và xếp sao cho không có hai bài cùng lượt Create đứng cạnh nhau. Kết quả: `mix.wav`.
4. **Video** — tool vẽ ảnh bìa + bảng nhân vật, tạo clip 8 giây, ghép thành `final/final.mp4` khớp độ dài nhạc.
   - **Tạo tiếp ảnh / clip thiếu**: chạy tiếp từ chỗ dừng, bỏ qua bước đã xong.
   - **▶ Xem Final**: xem video. **📂 Mở thư mục**: mở trong Explorer/Finder.
5. **YouTube** — tool tải lên **bản nháp** kèm tiêu đề, mô tả, thẻ, thumbnail, rồi làm **Short** 45 giây.
   Bạn vào YouTube Studio kiểm tra và **tự bấm công khai**.

### Sản xuất hàng loạt

Ở trang Projects, nhập **số lượng N**: AI nghĩ N ý tưởng khác nhau (cùng nhạc cụ / thể loại / phong cách) rồi chạy tuần tự trọn chuỗi cho từng project.

---

## 3. 🖥 Trình duyệt chạy ngầm & popup

Tool điều khiển nhiều trình duyệt: Suno, ChatGPT, Gemini, Muse, YouTube.

- **Windows:** mặc định các cửa sổ này **chạy ẩn** (ngoài màn hình) để không làm phiền bạn.
  - Nút **🖥 Trình duyệt** trên thanh trên cùng: bật/tắt «Tự ẩn trình duyệt khi chạy», **Hiện / Ẩn** từng cửa sổ hoặc tất cả.
- **macOS:** cửa sổ luôn hiện (chưa hỗ trợ ẩn).

Khi cần bạn (đăng nhập, xác minh «tôi không phải robot», lỗi lạ), tool hiện **popup «⚠️ … cần bạn xử lý»**:
- **🖥 Hiện trình duyệt** → làm việc cần làm trong cửa sổ đó → tool tự chạy tiếp.
- **Đóng popup** → bỏ qua thông báo (trình duyệt vẫn ở trạng thái cũ).

Cửa sổ đăng nhập lần đầu luôn hiện, không ẩn.

---

## 4. Quản lý project & ổ đĩa

| Việc | Cách làm |
|---|---|
| **Vị trí lưu** | `media/YYYY-MM/<ngày tên (#id)>/` — gồm `tracks/`, `mix/`, `images/`, `clips/`, `final/`. |
| **Đổi tên** | Đổi cả thư mục; chữ trên thumbnail / intro được vẽ lại. |
| **Xoá** | Chuyển vào **🗑 Thùng rác** 7 ngày (khôi phục được), sau đó mới xoá hẳn. Chọn nhiều project để xoá một lần. |
| **Dung lượng** | Trang Projects → **🧹 Dọn dữ liệu thừa** để xem và dọn file tạm. |

---

## 5. Biến môi trường (nâng cao)

| Biến | Tác dụng |
|---|---|
| `MM_NO_AUTO_UPDATE=1` | Tắt tự cập nhật khi mở tool |
| `MM_SUNO_PROMPT_ENGINE=api` | Producer viết prompt Suno qua API thay vì ChatGPT web |
| `MM_BLOCK_CHATGPT_WEB=1` | Không dùng ChatGPT web (thumbnail / producer dùng phương án khác) |

Cách đặt biến:

```powershell
$env:MM_NO_AUTO_UPDATE = "1"; .\start.bat
```

```bash
MM_NO_AUTO_UPDATE=1 bash start_mac.command
```

---

## <a id="sự-cố"></a>6. Sự cố

| Hiện tượng | Nguyên nhân / cách xử lý |
|---|---|
| Tool đứng ở «chờ đăng nhập» | Popup → **Hiện trình duyệt** → tự đăng nhập. |
| Suno hiện xác minh «Verify you are human» | Bạn tự xác minh trong cửa sổ Suno. Tool chờ rồi chạy tiếp. |
| Gemini «unusual activity» / Flow bị chặn | Cờ gắn với profile trình duyệt. Dùng Muse (mặc định), hoặc đổi profile, hoặc «Tạo video thủ công». |
| Gemini trả chữ thay vì ảnh | Tool tự bật «Tạo hình ảnh» và thử lại. Vẫn lỗi → bấm **Tạo tiếp ảnh thiếu**. |
| Muse từ chối mô tả ảnh | Tool tự viết bản mô tả trung tính hơn, nếu vẫn bị từ chối thì chuyển sang Gemini. |
| YouTube không thấy ô Tiêu đề / không tải được video dài | Kênh chưa bật tính năng trung cấp (xác minh số điện thoại trong YouTube Studio). |
| `ECONNREFUSED` với GPMLogin | GPMLogin chưa mở / chưa bật Local API, hoặc còn Chrome cũ giữ profile → đóng hẳn cửa sổ profile đó rồi thử lại. |
| QC báo thiếu trọng số PANNs | Tool tự tải `~/panns_data/Cnn14_mAP=0.431.pth` lần đầu (~330 MB). Mạng chặn → tải tay từ <https://zenodo.org/record/3987831>. |
| Lỗi «409 đang bận» | Project đang có tác vụ khác chạy — chờ xong hoặc huỷ tác vụ ở thanh tác vụ. |
| Xem log | `data/logs/backend.log` (app Windows), hoặc cửa sổ console / Terminal. |

Báo lỗi: tạo issue tại <https://github.com/lucasstudio1228/Healing_Youtube/issues>.

> ⚠️ **Đừng dán** API key, cookie hay nội dung `.env` / `data/` vào issue.
