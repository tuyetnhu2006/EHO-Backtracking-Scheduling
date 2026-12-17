# EHO-Backtracking-Scheduling
Ứng dụng lập lịch và tối ưu hóa ca làm việc cho nhân viên bằng hai thuật toán Backtracking và Elephant Herding Optimization (EHO).
## Thông tin đồ án
  - **Học phần:** Trí tuệ nhân tạo
  - **Đề tài:** ỨNG DỤNG THUẬT TOÁN BACKTRACK VÀ ELEPHANT HERDING OPTIMIZATION CHO BÀI TOÁN SCHEDULING PROB
  - **Giảng viên:** Đặng Ngọc Hoàng Thành

## Thành viên nhóm
| STT | Tên | MSSV | Tài khoản GitHub |
|---|---|---|---|
| 1 | Trần Thị Tuyết Như| 31241023442 | tuyetnhu2006|
| 2 | Phạm Thị Phương Nam | 31241027015 | PNem06|
| 3 | Trần Thị Thanh Hiền | 31241023381 | birb109 |
| 4 | Trần Anh Tuấn | 31241025513 | AT2711|

## Kiểm tra ràng buộc

`core/constraint_checker.py` hỗ trợ cả dữ liệu lịch 7 ngày của dự án (`data`, `cells`) và dạng nhân viên/ca/phân công tổng quát. `core/evaluation.py` dùng chung bộ kiểm tra này; giờ mục tiêu, ca tối mục tiêu và nguyện vọng vẫn là ràng buộc mềm.

## Dữ liệu nhân viên

Màn hình **Quản lý nhân viên** đọc danh sách từ `datasets/medium.json` và kiểm tra dữ liệu qua `core/data_manager.py` / `core/validate_data.py`. Lưới hiển thị tối đa 10 nhân viên mỗi trang; tìm kiếm và bộ lọc áp dụng trên toàn bộ danh sách. Tệp hiện có 27 hồ sơ mẫu, gồm số điện thoại giả lập, 24 nhân viên đang làm và 3 hồ sơ “Đã nghỉ”; đây chưa phải dữ liệu nhân sự thực của một cửa hàng. Hãy thay số giả lập bằng số thật trước khi sử dụng và cập nhật trường `employees` trong JSON để quản lý danh sách. Giao diện cho phép thêm hồ sơ mới với mã tự sinh theo mã lớn nhất hiện có. Hồ sơ “Đã nghỉ” vẫn được giữ trong danh sách nhưng không được dùng để xếp lịch; chỉ hồ sơ này mới có thể xóa qua giao diện sau khi xác nhận. Chỉ mở chế độ chỉnh sửa khi nhân viên không có phân công từ hôm nay trở đi; **Lưu** cập nhật JSON và **Hủy** bỏ thay đổi chưa lưu.
