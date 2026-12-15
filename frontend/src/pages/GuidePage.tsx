import { Link } from 'react-router-dom';
import AppShell from '../components/layout/AppShell';
import Section from '../components/shared/Section';
import { StepTrack, PROJECT_STATE } from '../components/projects/ProjectProgressView';
import type { ProgressStep } from '../types';

const DEMO_STEPS: ProgressStep[] = [
  { key: 'music', label: 'Nhạc', state: 'done', detail: '' },
  { key: 'mix', label: 'Mix', state: 'done', detail: '' },
  { key: 'images', label: 'Ảnh', state: 'running', detail: '' },
  { key: 'clips', label: 'Clip', state: 'pending', detail: '' },
  { key: 'final', label: 'Video', state: 'pending', detail: '' },
  { key: 'youtube', label: 'Nháp YT', state: 'pending', detail: '' },
  { key: 'short', label: 'Short', state: 'pending', detail: '' },
];

function Step({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <li className="flex gap-4">
      <span className="flex h-8 w-8 shrink-0 items-center justify-center rounded-full bg-accent text-sm font-bold text-white">
        {n}
      </span>
      <div className="min-w-0 flex-1 pb-6">
        <h3 className="mb-1 font-semibold text-white">{title}</h3>
        <div className="space-y-1.5 text-sm leading-relaxed text-gray-400">{children}</div>
      </div>
    </li>
  );
}

const GLOSSARY: [string, string][] = [
  ['Suno', 'Trang web AI tạo nhạc. Tool tự mở Suno, điền prompt, bấm Create, tải file WAV về.'],
  ['Lượt Create / credit', 'Mỗi lần bấm Create trên Suno ra 2 bài và tốn credit (Max Mode ≈ 20 credit). Tool có trần an toàn, không bao giờ tự mua thêm.'],
  ['Styles / Exclude', 'Hai ô mô tả nhạc trên Suno: Styles = muốn nghe gì, Exclude = không muốn có gì. ChatGPT tự viết cho từng lượt Create.'],
  ['Mix', 'Ghép các bài thành 1 file nhạc dài (vd 60–120 phút), có chuyển bài mượt và cân bằng âm lượng.'],
  ['Ảnh / Clip', 'Ảnh bìa + 2 bảng nhân vật (Muse.ai/Gemini vẽ) → các đoạn video ngắn 8 giây (clip) làm hình nền.'],
  ['Video (final)', 'Clip lặp mượt theo suốt bản mix → file final.mp4 hoàn chỉnh.'],
  ['Nháp YT', 'Tool tải video lên kênh YouTube ở chế độ BẢN NHÁP. Bạn tự vào YouTube Studio xem lại rồi mới xuất bản.'],
  ['Short', 'Video dọc 45 giây cắt từ video chính, cũng lưu nháp cùng kênh.'],
  ['Lô (batch)', 'Tạo nhiều project một lúc; tool chạy lần lượt từng project.'],
];

export default function GuidePage() {
  return (
    <AppShell
      title="Hướng dẫn sử dụng"
      subtitle="Đọc 2 phút là dùng được — từ ý tưởng đến bản nháp YouTube."
    >
      <div className="mx-auto max-w-4xl space-y-5">
        <Section icon="🚀" title="Bắt đầu nhanh — 4 bước" highlight>
          <ol className="mt-2">
            <Step n={1} title="Chuẩn bị một lần (⚙️ Cài đặt ở thanh bên trái)">
              <p>• <b className="text-gray-200">ChatGPT web</b>: bấm nút mở ChatGPT trong Cài đặt và <b>tự đăng nhập</b> — dùng để viết prompt nhạc và thumbnail.</p>
              <p>• <b className="text-gray-200">Suno</b>: bấm nút mở trình duyệt Suno và tự đăng nhập tài khoản Suno.</p>
              <p>• <b className="text-gray-200">Kênh YouTube</b>: thêm kênh qua GPMLogin (mỗi kênh 1 profile đã đăng nhập sẵn).</p>
              <p className="text-xs text-gray-500">Tool không bao giờ tự nhập mật khẩu/mã OTP — bạn đăng nhập một lần, phiên được lưu lại.</p>
            </Step>
            <Step n={2} title="Tạo project">
              <p>Vào <Link to="/projects" className="text-violet-300 hover:underline">📁 Dự án</Link> → bấm <b className="text-gray-200">+ Tạo project mới</b>.
                Nhập tên/ý tưởng (gõ tiếng Việt được, tool tự dịch), chọn nhạc cụ, thể loại, kênh và thời lượng video.</p>
              <p>Cuối form chọn cách chạy:</p>
              <p>• <b className="text-violet-200">✨ FULL AUTO</b> — tự làm hết: nhạc → mix → ảnh → video → nháp YouTube → Short.</p>
              <p>• <b className="text-emerald-300">🎵 AUTO AUDIO</b> — chỉ làm nhạc và mix rồi dừng (khi bạn tự làm video).</p>
            </Step>
            <Step n={3} title="Theo dõi — không cần ngồi canh">
              <p>Mỗi thẻ project có dãy 7 bước. Ví dụ đang ở bước Ảnh:</p>
              <div className="my-2 rounded-xl bg-background/60 p-3"><StepTrack steps={DEMO_STEPS} /></div>
              <p>Thanh dưới đáy màn hình luôn hiện việc đang chạy — bấm vào để mở đúng project.</p>
              <p>Khi thấy <b className="text-amber-300">⚠️ Cần bạn xử lý</b> (đăng nhập hết hạn, Suno hỏi «Verify you are human»…):
                bấm <b className="text-gray-200">🖥 Trình duyệt</b> ở góc trên, tự xử lý trong cửa sổ đó, rồi bấm <b className="text-gray-200">⏵ Tiếp tục</b> trong project.</p>
            </Step>
            <Step n={4} title="Kiểm tra và xuất bản">
              <p>• Tab <b className="text-gray-200">② Ghép nhạc</b>: nghe rà soát từng bài, bài lỗi bấm tạo lại.</p>
              <p>• Tab <b className="text-gray-200">③ Video & YouTube</b>: bấm <b>▶ Xem Final</b> để xem video hoàn chỉnh.</p>
              <p>• Vào YouTube Studio, mở bản nháp tool đã lưu → xem lại → tự bấm xuất bản.</p>
            </Step>
          </ol>
        </Section>

        <Section icon="🎨" title="Ý nghĩa màu sắc">
          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
            {(['done', 'running', 'blocked', 'error', 'stopped', 'new'] as const).map((k) => {
              const m = PROJECT_STATE[k];
              return (
                <div key={k} className={`flex items-center gap-2 rounded-lg border px-3 py-2 text-sm ${m.cls}`}>
                  <span>{m.icon}</span>
                  <b>{m.text}</b>
                  <span className="text-xs opacity-80">
                    {{
                      done: '— đã có video + nháp YouTube',
                      running: '— tool đang tự làm, cứ để đó',
                      blocked: '— tool đang chờ bạn (đăng nhập / xác minh)',
                      error: '— có lỗi, mở project xem chi tiết',
                      stopped: '— làm xong vài bước, bấm chạy tiếp',
                      new: '— mới tạo, chưa bấm chạy',
                    }[k]}
                  </span>
                </div>
              );
            })}
          </div>
        </Section>

        <Section icon="📖" title="Thuật ngữ">
          <dl className="grid grid-cols-1 gap-x-6 gap-y-3 md:grid-cols-2">
            {GLOSSARY.map(([term, desc]) => (
              <div key={term}>
                <dt className="text-sm font-semibold text-gray-200">{term}</dt>
                <dd className="text-xs leading-relaxed text-gray-500">{desc}</dd>
              </div>
            ))}
          </dl>
        </Section>

        <Section icon="❓" title="Câu hỏi thường gặp" collapsible defaultOpen storageKey="guide-faq">
          <div className="space-y-3 text-sm text-gray-400">
            <p><b className="text-gray-200">Lúc nào tốn credit Suno?</b><br />Chỉ khi tool bấm Create (nút FULL AUTO / AUTO AUDIO / ▶ Start, hoặc tạo lại bài lỗi). Viết prompt, Dry-run, mở trình duyệt đều miễn phí. Nếu ChatGPT chưa viết được prompt đạt chuẩn, tool dừng TRƯỚC khi mở Suno.</p>
            <p><b className="text-gray-200">Muốn dừng giữa chừng?</b><br />Thanh dưới đáy / trong project có ⏸ Tạm dừng (chạy tiếp được) và ✕ Huỷ. Phần đã làm luôn được giữ lại.</p>
            <p><b className="text-gray-200">Lỡ xoá project?</b><br />Project vào 🗑 Thùng rác 7 ngày, khôi phục được (menu «Quản lý» ở trang Dự án).</p>
            <p><b className="text-gray-200">Trình duyệt không hiện ra?</b><br />Tool chạy trình duyệt ẩn để không làm phiền. Bấm 🖥 Trình duyệt để hiện. Khi cần bạn, tool tự bật popup.</p>
            <p><b className="text-gray-200">Cập nhật tool lên bản mới thế nào?</b><br />Tool tự cập nhật mỗi lần mở. Muốn cập nhật ngay: đóng tool rồi double-click <b>update.bat</b> (Mac: <b>update_mac.command</b>) trong thư mục tool — dữ liệu, project và đăng nhập được giữ nguyên.</p>
            <p><b className="text-gray-200">Tool có tự đăng video công khai không?</b><br />Không. Tool chỉ lưu <b>bản nháp</b>; xuất bản luôn do bạn tự bấm trên YouTube Studio.</p>
          </div>
        </Section>
      </div>
    </AppShell>
  );
}
