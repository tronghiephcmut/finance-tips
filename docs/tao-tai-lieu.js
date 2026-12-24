// Chạy: node docs/tao-tai-lieu.js — cập nhật tài liệu sau khi sửa câu hỏi hoặc thang điểm.
const fs = require('node:fs');
const path = require('node:path');
const { SECTIONS } = require('../danh-gia-core.js');
const conditional = { youngest: 'có con', share: 'có tài sản', edu: 'có con từ 18 tuổi trở xuống', retireAge: 'chưa nghỉ hưu', goalAmount: 'có mục tiêu', goalYears: 'có mục tiêu', goalSaved: 'có mục tiêu', goalMonthly: 'có mục tiêu' };
const special = { net: 'Điểm = tài sản ròng so với số năm thu nhập nên có ở độ tuổi: dưới 25: 0,3 năm; 25–34: 1; 35–44: 3; 45–54: 6; từ 55: 8.', life: 'Không có người phụ thuộc thì tối thiểu 8 điểm.', debts: 'Lấy điểm của khoản nợ rủi ro nhất.', goal: 'Trọng số 35%. Điểm = số tiền dự kiến có được (lãi 6%/năm) chia cho số cần có; chưa có mục tiêu thì 0 điểm.' };
let n = 0, md = '# Bộ câu hỏi đánh giá sức khỏe tài chính cá nhân\n\nĐiểm mỗi trụ cột là trung bình có trọng số của các câu (thang 0–10). Điểm tổng là trung bình cộng 7 trụ cột. Xanh từ 7, vàng 4–6,9, đỏ dưới 4.\n\nCâu bị ẩn được bỏ khỏi phép tính, trọng số chia lại cho các câu còn lại. Từng lỗ vì đòn bẩy mà vẫn dùng margin, hoặc sẵn sàng vay thêm khi giá giảm, thì trụ cột Hành vi tối đa 3 điểm.\n';
SECTIONS.forEach((s, i) => {
    md += `\n## ${i ? `Trụ cột ${i}: ` : ''}${s.title}\n`;
    for (const q of s.questions) {
        md += `\n**${++n}. ${q.text}**${q.weight ? ` (trọng số ${q.weight}%)` : ''}${conditional[q.id] ? ` *(chỉ hỏi khi ${conditional[q.id]})*` : ''}\n\n`;
        if (q.hint) md += `${q.hint}\n\n`;
        if (special[q.id]) md += `${special[q.id]}\n\n`;
        md += q.options ? q.options.map((o) => `- ${o[1]}${o[2] !== null && o[2] !== undefined ? `: ${String(o[2]).replace('.', ',')} điểm` : ''}`).join('\n') + '\n' : `- ${q.type === 'number' ? `Nhập số, đơn vị: ${q.unit}` : 'Nhập chữ'}\n`;
    }
});
fs.writeFileSync(path.join(__dirname, 'bo-cau-hoi-danh-gia-tai-chinh.md'), md);
console.log(`${n} câu`);
