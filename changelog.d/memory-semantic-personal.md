---
bump: minor
title: Search memory by meaning, and keep personal notes apart from shared memory
---
## vi
### Thêm mới
- **Tìm trí nhớ theo nghĩa.** Trang Công cụ có thêm thẻ "Tìm theo nghĩa (vector)": bấm Cài một lần (khoảng 400 MB, miễn phí, chạy ngay trên máy chủ). Sau đó hỏi "tiền bán hàng" cũng ra ghi chú viết "doanh thu". Chưa cài thì mọi thứ tìm theo từ khoá như cũ.
- **AI có công cụ tìm trí nhớ riêng** (`javis_memory_search`): trả về các ghi chú liên quan nhất kèm đường dẫn và số dòng.
- **Trí nhớ chung của văn phòng và ghi chú riêng từng người.** Ghi chú riêng nằm ở `memory/people/<tên đăng nhập>/`. Nhân viên chỉ thấy trí nhớ chung và ghi chú của mình, không thấy của đồng nghiệp (kể cả khi tìm kiếm, xem đồ thị, mở trang Tệp). Quản trị viên vẫn thấy tất cả.

### Cải thiện
- Trong chat của nhân viên, AI được dặn lưu chuyện riêng của người đó vào thư mục riêng và không tiết lộ ghi chú của người khác.

## en
### Added
- **Search memory by meaning.** The Tools page has a new "Search by meaning (vectors)" card: press Install once (about 400 MB, free, runs on the server). After that, asking about "money from sales" also finds a note that says "revenue". Without it every search stays on keywords as before.
- **The AI has its own memory search tool** (`javis_memory_search`): it returns the best matching notes with file path and lines.
- **Shared office memory and each person's own notes.** Personal notes live in `memory/people/<username>/`. A staff member sees the shared memory and their own notes only, never a colleague's (in search, on the graph and on the Files page). The admin still sees everything.

### Improved
- In a staff member's chat the AI is told to keep that person's private matters in their own folder and not to reveal anyone else's notes.
