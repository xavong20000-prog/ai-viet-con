---
bump: minor
title: Let the admin choose which areas staff accounts may use
---
## vi
### Thêm mới
- **Quyền của nhân viên.** Trang Tài khoản có bảng tick: nhân viên được dùng khu nào thì tick (Terminal, Cài đặt, Mô hình AI, Công cụ, Kết nối, Nhiệm vụ...). Mặc định mở hết cho nhân viên.
- **Chat vẫn riêng tư.** Mỗi người chỉ thấy chat của mình, trừ khi quản trị viên tích "Cho nhân viên xem chat của nhau" (khi đó mới mở thêm hội thoại khách, xuất và sao lưu dữ liệu).
- **Vẫn chỉ quản trị viên** quản lý nhân viên, đổi mật khẩu admin, tạo khoá API và xem nhật ký bảo mật.

### Bảo mật
- Mở Terminal hoặc Cài đặt cho nhân viên nghĩa là họ đọc được dữ liệu và khoá API của người khác. Chỉ nên mở khi cả nhóm đáng tin.

## en
### Added
- **Staff access.** The Account page has a tick list of what staff may use (Terminal, Settings, Models, Plugins, Connections, Tasks...). Everything is open to staff by default.
- **Chats stay private.** Each person sees only their own chats unless the admin ticks "Let staff see each other's chats" (only then customer conversations, export and backup open too).
- **Admin only, always:** managing staff, changing the admin password, creating API tokens and reading the security log.

### Security
- With Terminal or Settings open, staff can read other people's data and API keys. Open them only for a trusted team.
