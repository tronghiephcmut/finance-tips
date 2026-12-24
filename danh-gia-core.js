/**
 * Bộ câu hỏi và cách chấm "Sức khỏe tài chính cá nhân" (7 trụ cột, thang 0–10).
 * Dùng chung cho trình duyệt và Node, chỉ gồm hàm thuần: cùng câu trả lời luôn ra cùng báo cáo.
 * Mỗi lựa chọn: [mã, nhãn, điểm 0–10, trị số ước tính]. Muốn đổi thang điểm thì sửa ngay tại đây.
 */
(function (root, factory) {
    if (typeof module === 'object' && module.exports) module.exports = factory();
    else root.Assessment = factory();
})(typeof self !== 'undefined' ? self : this, function () {
    const RATE = 0.06;      // lợi suất giả định mỗi năm
    const WITHDRAW = 0.04;  // quy tắc rút 4% khi nghỉ hưu

    const has = (a, id, v) => (a[id] || []).includes(v);
    const hasKids = (a) => !!a.kids && a.kids !== '0';
    const hasGoal = (a) => !!a.goal && a.goal !== 'none';

    const SECTIONS = [
        { id: 'info', title: 'Thông tin chung', intro: 'Dùng để hiểu hoàn cảnh, không chấm điểm.', questions: [
            { id: 'name', type: 'text', text: 'Họ và tên', max: 80 },
            { id: 'age', type: 'one', text: 'Độ tuổi', options: [['lt25', 'Dưới 25', null, 0.3], ['25', '25–34', null, 1], ['35', '35–44', null, 3], ['45', '45–54', null, 6], ['55', 'Từ 55', null, 8]] },
            { id: 'job', type: 'one', text: 'Nghề nghiệp chính', options: [['salary', 'Nhân viên hưởng lương'], ['public', 'Công chức, viên chức'], ['owner', 'Chủ doanh nghiệp, hộ kinh doanh'], ['free', 'Tự do, hoa hồng'], ['home', 'Nội trợ, đang nghỉ việc'], ['retired', 'Đã nghỉ hưu']] },
            { id: 'marital', type: 'one', text: 'Tình trạng hôn nhân', options: [['single', 'Độc thân'], ['married', 'Đã kết hôn'], ['divorced', 'Ly hôn, góa']] },
            { id: 'kids', type: 'one', text: 'Số con đang nuôi', options: [['0', 'Không có'], ['1', '1 con'], ['2', '2 con'], ['3', 'Từ 3 con']] },
            { id: 'youngest', type: 'one', text: 'Tuổi của con nhỏ nhất', show: hasKids, options: [['0', 'Dưới 6 tuổi'], ['6', '6–12 tuổi'], ['13', '13–18 tuổi'], ['18', 'Trên 18 tuổi']] },
            { id: 'dependents', type: 'many', text: 'Ngoài con, bạn còn chu cấp thường xuyên cho ai?', options: [['none', 'Không ai'], ['parents', 'Cha mẹ'], ['relatives', 'Anh chị em, người thân khác']] },
            { id: 'income', type: 'one', text: 'Tổng thu nhập thực nhận mỗi tháng của gia đình', hint: 'Tính trung bình 12 tháng, gồm thu nhập của vợ hoặc chồng.', options: [['0', 'Dưới 10 triệu', null, 8], ['10', '10–20 triệu', null, 15], ['20', '20–40 triệu', null, 30], ['40', '40–80 triệu', null, 60], ['80', '80–150 triệu', null, 115], ['150', 'Trên 150 triệu', null, 200]] }
        ] },
        { id: 'cash', title: 'Dòng tiền', questions: [
            { id: 'surplus', type: 'one', weight: 45, text: 'Sau mọi chi tiêu và trả nợ, mỗi tháng còn lại khoảng bao nhiêu phần thu nhập?', options: [['0', 'Không còn, hoặc bị thiếu', 0, 0], ['5', 'Dưới 10%', 3, 0.05], ['15', '10–20%', 6, 0.15], ['30', '20–40%', 8.5, 0.3], ['50', 'Trên 40%', 10, 0.45]] },
            { id: 'withdraw', type: 'one', weight: 25, text: '12 tháng qua, bạn có phải rút tiết kiệm hoặc vay để chi tiêu hằng tháng?', options: [['often', 'Từ 3 lần', 0], ['some', '1–2 lần', 5], ['no', 'Không', 10]] },
            { id: 'stable', type: 'one', weight: 15, text: 'Thu nhập của gia đình ổn định đến mức nào?', options: [['yes', 'Ổn định, gần như cố định', 10], ['mid', 'Có tháng cao, tháng thấp', 6], ['no', 'Rất thất thường', 2]] },
            { id: 'track', type: 'one', weight: 15, text: 'Bạn có ghi chép hoặc lập ngân sách chi tiêu?', options: [['yes', 'Đều đặn hằng tháng', 10], ['some', 'Thỉnh thoảng', 5], ['no', 'Không', 1]] }
        ] },
        { id: 'reserve', title: 'Dự phòng', questions: [
            { id: 'months', type: 'one', weight: 70, text: 'Nếu mất toàn bộ thu nhập, tiền rút được ngay đủ sống bao lâu?', hint: 'Chỉ tính tiền mặt, tài khoản, tiết kiệm. Không tính nhà đất, cổ phiếu, vàng.', options: [['0', 'Dưới 1 tháng', 0, 0.5], ['1', '1–3 tháng', 3, 2], ['3', '3–6 tháng', 6.5, 4.5], ['6', '6–12 tháng', 9, 9], ['12', 'Trên 12 tháng', 10, 12]] },
            { id: 'source', type: 'one', weight: 30, text: 'Cần gấp số tiền bằng 3 tháng thu nhập trong 1 tuần, bạn lấy từ đâu trước tiên?', options: [['cash', 'Tiền có sẵn', 10], ['sell', 'Bán vàng, cổ phiếu', 6], ['family', 'Mượn người thân', 3], ['loan', 'Vay ngân hàng, thẻ, ứng dụng', 1], ['none', 'Không xoay được', 0]] }
        ] },
        { id: 'debt', title: 'Nợ', questions: [
            { id: 'debts', type: 'many', weight: 20, text: 'Bạn đang có những khoản nợ nào?', options: [['none', 'Không có nợ', 10], ['home', 'Vay mua nhà đất', 8], ['car', 'Vay mua xe', 7], ['business', 'Vay kinh doanh', 6], ['family', 'Mượn người thân', 6], ['consumer', 'Vay tiêu dùng, trả góp', 4], ['margin', 'Margin chứng khoán', 3], ['app', 'Vay ứng dụng, vay nóng', 0]] },
            { id: 'ratio', type: 'one', weight: 40, text: 'Mỗi tháng, tiền trả nợ (gốc và lãi) chiếm bao nhiêu thu nhập?', options: [['0', 'Không phải trả nợ', 10], ['5', 'Dưới 10%', 9], ['20', '10–30%', 7], ['40', '30–50%', 3], ['60', 'Trên 50%', 0]] },
            { id: 'card', type: 'one', weight: 25, text: 'Bạn trả thẻ tín dụng thế nào?', options: [['na', 'Không dùng thẻ', 10], ['full', 'Luôn trả đủ', 10], ['some', 'Có lúc chỉ trả tối thiểu', 4], ['min', 'Thường xuyên chỉ trả tối thiểu', 0]] },
            { id: 'late', type: 'one', weight: 15, text: '12 tháng qua, bạn có trả nợ trễ hạn?', options: [['no', 'Không', 10], ['some', '1–2 lần', 5], ['often', 'Từ 3 lần', 0]] }
        ] },
        { id: 'protect', title: 'Bảo vệ', questions: [
            { id: 'life', type: 'one', weight: 45, text: 'Người thu nhập chính có bảo hiểm nhân thọ hoặc tử kỳ với mức chi trả bao nhiêu?', hint: 'Tính số tiền gia đình nhận được khi người đó qua đời.', options: [['no', 'Không có', 0], ['unknown', 'Có, nhưng không rõ mức chi trả', 3], ['low', 'Dưới 3 năm thu nhập', 4], ['mid', '3–10 năm thu nhập', 8], ['high', 'Trên 10 năm thu nhập', 10]] },
            { id: 'premium', type: 'one', text: 'Tổng phí bảo hiểm nhân thọ, sức khỏe tự đóng chiếm bao nhiêu thu nhập?', options: [['0', 'Không đóng'], ['3', 'Dưới 5%'], ['7', '5–10%'], ['12', '10–15%'], ['20', 'Trên 15%']] },
            { id: 'health', type: 'one', weight: 35, text: 'Bảo hiểm y tế, sức khỏe tốt nhất bạn đang có', options: [['no', 'Không có', 0], ['basic', 'Chỉ BHYT nhà nước', 4], ['company', 'BHYT và bảo hiểm sức khỏe công ty', 7], ['private', 'BHYT và bảo hiểm sức khỏe tự mua', 10]] },
            { id: 'social', type: 'one', weight: 20, text: 'Bạn đóng bảo hiểm xã hội thế nào?', options: [['full', 'Theo đúng lương thực nhận', 10], ['low', 'Thấp hơn lương thực nhận', 5], ['self', 'Tự nguyện', 6], ['no', 'Không đóng', 0], ['done', 'Đã hưởng lương hưu', 10]] }
        ] },
        { id: 'assets', title: 'Tài sản', questions: [
            { id: 'net', type: 'one', weight: 35, text: 'Tài sản ròng của gia đình', hint: 'Tổng giá trị nhà đất, tiền, vàng, cổ phiếu, phần vốn kinh doanh trừ đi toàn bộ nợ.', options: [['neg', 'Âm (nợ nhiều hơn tài sản)', null, 0], ['0', 'Dưới 500 triệu', null, 250], ['05', '500 triệu–2 tỷ', null, 1250], ['2', '2–5 tỷ', null, 3500], ['5', '5–15 tỷ', null, 10000], ['15', 'Trên 15 tỷ', null, 20000]] },
            { id: 'main', type: 'one', text: 'Loại tài sản chiếm phần lớn nhất', options: [['home', 'Nhà đang ở'], ['land', 'Bất động sản đầu tư'], ['deposit', 'Tiền gửi, trái phiếu'], ['gold', 'Vàng, ngoại tệ'], ['stock', 'Cổ phiếu, chứng chỉ quỹ'], ['crypto', 'Tiền mã hóa'], ['biz', 'Vốn kinh doanh'], ['none', 'Chưa có tài sản đáng kể']] },
            { id: 'share', type: 'one', weight: 25, show: (a) => a.main !== 'none', text: 'Loại lớn nhất đó chiếm khoảng bao nhiêu tổng tài sản?', options: [['30', 'Dưới 40%', 10], ['50', '40–60%', 7], ['70', '60–80%', 4], ['90', 'Trên 80%', 1]] },
            { id: 'liquid', type: 'one', weight: 25, text: 'Phần có thể đổi thành tiền trong 1 tuần chiếm bao nhiêu tổng tài sản?', options: [['3', 'Dưới 5%', 0], ['10', '5–15%', 4], ['20', '15–30%', 8], ['40', 'Trên 30%', 10]] },
            { id: 'passive', type: 'one', weight: 15, text: 'Thu nhập không cần đi làm (cho thuê, lãi, cổ tức) chiếm bao nhiêu tổng thu nhập?', options: [['0', 'Không có', 0], ['5', 'Dưới 10%', 3], ['20', '10–30%', 6], ['40', '30–50%', 8], ['60', 'Trên 50%', 10]] }
        ] },
        { id: 'future', title: 'Hưu trí & Mục tiêu', questions: [
            { id: 'goal', type: 'one', text: 'Mục tiêu tài chính quan trọng nhất của bạn (ngoài nghỉ hưu)', options: [['none', 'Chưa xác định'], ['house', 'Mua nhà, đất'], ['abroad', 'Cho con du học'], ['study', 'Học phí trong nước cho con'], ['car', 'Mua xe'], ['biz', 'Mở kinh doanh'], ['wealth', 'Tích lũy tài sản']] },
            { id: 'goalAmount', type: 'number', unit: 'tỷ đồng', min: 0.01, max: 1000, show: hasGoal, text: 'Số tiền cần có', hint: 'Ví dụ 1,5 là một tỷ rưỡi.' },
            { id: 'goalYears', type: 'number', unit: 'năm nữa', min: 0.5, max: 50, show: hasGoal, text: 'Cần có sau bao lâu' },
            { id: 'goalSaved', type: 'number', unit: 'tỷ đồng', min: 0, max: 1000, show: hasGoal, text: 'Đã để riêng cho mục tiêu này', hint: 'Chưa có thì nhập 0.' },
            { id: 'goalMonthly', type: 'number', unit: 'triệu đồng/tháng', min: 0, max: 10000, show: hasGoal, text: 'Mỗi tháng đang để thêm cho mục tiêu này', hint: 'Chưa có thì nhập 0.' },
            { id: 'edu', type: 'one', weight: 25, show: (a) => hasKids(a) && a.youngest !== '18', text: 'Bạn đã chuẩn bị quỹ học tập cho con?', options: [['no', 'Chưa', 0], ['idea', 'Có dự tính, chưa để riêng tiền', 3], ['yes', 'Đang để riêng đều đặn', 10]] },
            { id: 'retireAge', type: 'one', show: (a) => a.job !== 'retired', text: 'Bạn muốn nghỉ hưu khi nào?', options: [['45', 'Trước 50 tuổi'], ['52', '50–55 tuổi'], ['58', '56–60 tuổi'], ['62', 'Sau 60 tuổi'], ['na', 'Chưa nghĩ tới']] },
            { id: 'retirePlan', type: 'one', weight: 40, text: 'Kế hoạch tiền cho lúc nghỉ hưu', options: [['no', 'Chưa tính', 0], ['guess', 'Ước lượng trong đầu', 3], ['number', 'Đã tính ra số tiền cần có', 6], ['doing', 'Đã tính và đang tích lũy theo kế hoạch', 10]] }
        ] },
        { id: 'habit', title: 'Hành vi', questions: [
            { id: 'drop', type: 'one', weight: 30, text: 'Khoản đầu tư giảm 20–30% trong thời gian ngắn, bạn sẽ (hoặc đã) làm gì?', options: [['all', 'Bán hết', 1], ['part', 'Bán một phần', 4], ['hold', 'Giữ, xem lại lý do đầu tư', 9], ['plan', 'Làm theo kế hoạch đã viết sẵn', 10], ['avg', 'Vay thêm để mua giá thấp', 0], ['na', 'Chưa từng đầu tư', 5]] },
            { id: 'basis', type: 'one', weight: 30, text: 'Bạn thường quyết định đầu tư dựa trên điều gì?', options: [['plan', 'Kế hoạch và tỷ trọng định trước', 10], ['self', 'Tự tìm hiểu từng cơ hội', 7], ['tip', 'Người quen, hội nhóm giới thiệu', 1], ['fomo', 'Thấy đang tăng thì mua', 1], ['na', 'Chưa đầu tư', 5]] },
            { id: 'loss', type: 'one', weight: 20, text: 'Khoản lỗ lớn nhất của bạn chủ yếu do đâu?', options: [['no', 'Chưa từng lỗ lớn', 10], ['market', 'Thị trường chung giảm', 7], ['tip', 'Nghe theo người khác', 3], ['lever', 'Dùng tiền vay, margin', 2], ['scam', 'Dự án hứa lãi cao, lừa đảo', 2]] },
            { id: 'impulse', type: 'one', weight: 20, text: 'Khi mua món đồ lớn (trên nửa tháng thu nhập), bạn thường', options: [['plan', 'Lên kế hoạch và để dành trước', 10], ['think', 'Cân nhắc vài ngày rồi mua', 7], ['fast', 'Thích là mua, trả góp nếu cần', 1]] }
        ] }
    ];

    const BY_ID = {};
    SECTIONS.forEach((s) => s.questions.forEach((q) => { BY_ID[q.id] = q; }));
    const visible = (q, a) => !q.show || q.show(a);
    const pick = (a, id) => (BY_ID[id].options || []).find((o) => o[0] === a[id]);
    const label = (a, id) => (pick(a, id) || [])[1] || '';
    const mid = (a, id) => (pick(a, id) || [])[3] || 0;
    const lower = (s) => s.charAt(0).toLowerCase() + s.slice(1);

    /** Trả về { mã câu: thông báo } cho những câu thiếu hoặc sai. sectionId: chỉ kiểm tra một phần. */
    function validate(a, sectionId) {
        const errors = {};
        for (const s of SECTIONS) {
            if (sectionId && s.id !== sectionId) continue;
            for (const q of s.questions) {
                if (!visible(q, a)) continue;
                const v = a[q.id];
                if (q.type === 'text') {
                    if (typeof v !== 'string' || !v.trim()) errors[q.id] = 'Hãy điền câu này.';
                    else if (v.length > q.max) errors[q.id] = `Tối đa ${q.max} ký tự.`;
                } else if (q.type === 'number') {
                    if (typeof v !== 'number' || !Number.isFinite(v)) errors[q.id] = 'Hãy nhập một con số.';
                    else if (v < q.min || v > q.max) errors[q.id] = `Nhập từ ${num(q.min, 2)} đến ${num(q.max)}.`;
                } else if (q.type === 'many') {
                    if (!Array.isArray(v) || !v.length || v.some((x) => !q.options.some((o) => o[0] === x))) errors[q.id] = 'Hãy chọn ít nhất một ý.';
                    else if (v.includes('none') && v.length > 1) errors[q.id] = 'Không thể chọn cùng lúc với ý "Không".';
                } else if (!pick(a, q.id)) errors[q.id] = 'Hãy chọn một ý.';
            }
        }
        return errors;
    }

    /** Chỉ giữ câu đang hiển thị, để câu trả lời cũ của câu đã ẩn không ảnh hưởng kết quả. */
    function clean(a) {
        const out = {};
        SECTIONS.forEach((s) => s.questions.forEach((q) => { if (visible(q, a) && a[q.id] !== undefined) out[q.id] = a[q.id]; }));
        return out;
    }

    function num(n, digits = 1) {
        return Number(n).toLocaleString('vi-VN', { maximumFractionDigits: digits });
    }
    const money = (trieu) => (trieu >= 1000 ? `${num(trieu / 1000)} tỷ` : `${num(Math.max(1, Math.round(trieu)), 0)} triệu`);
    const score1 = (n) => n.toFixed(1).replace('.', ',');
    const round1 = (n) => Math.round(n * 10) / 10;
    const color = (n) => (n >= 7 ? 'green' : n >= 4 ? 'yellow' : 'red');

    function average(parts) {
        const used = parts.filter(([v]) => v !== null && v !== undefined);
        const total = used.reduce((t, [, w]) => t + w, 0);
        return total ? round1(used.reduce((t, [v, w]) => t + v * w, 0) / total) : 0;
    }

    /** Mục tiêu: số tiền dự kiến có được và số cần để dành mỗi tháng, tính theo triệu đồng. */
    function projectGoal(a) {
        if (!hasGoal(a)) return null;
        const need = a.goalAmount * 1000, n = a.goalYears, grow = Math.pow(1 + RATE, n), perMonth = 12 * (grow - 1) / RATE;
        const have = a.goalSaved * 1000 * grow + a.goalMonthly * perMonth;
        return { need, have, ratio: have / need, monthly: Math.max(0, (need - a.goalSaved * 1000 * grow) / perMonth) };
    }

    function buildReport(input) {
        const a = clean(input);
        const errors = validate(a);
        if (Object.keys(errors).length) {
            const err = new Error('Bài đánh giá còn câu chưa trả lời hoặc chưa hợp lệ.');
            err.fields = errors;
            throw err;
        }

        const income = mid(a, 'income'), saveRate = mid(a, 'surplus'), spend = income * (1 - saveRate), surplus = income * saveRate;
        const dependents = hasKids(a) && a.youngest !== '18' || has(a, 'dependents', 'parents') || has(a, 'dependents', 'relatives');
        const margin = has(a, 'debts', 'margin'), noDebt = has(a, 'debts', 'none');
        const goal = projectGoal(a);
        const goalName = lower(label(a, 'goal'));
        const reserveMonths = dependents || a.stable !== 'yes' ? 6 : 3;
        const reserveNeed = spend * reserveMonths;
        const cover = income * 12 * 10;
        const retireNeed = spend * 12 / WITHDRAW;
        const asset = lower(label(a, 'main'));

        // ---- Điểm từng trụ cột ----
        const special = {
            debts: () => Math.min(...a.debts.map((d) => BY_ID.debts.options.find((o) => o[0] === d)[2])),
            // Chưa ai phụ thuộc thì chưa có bảo hiểm nhân thọ không phải rủi ro lớn.
            life: () => (dependents ? pick(a, 'life')[2] : Math.max(8, pick(a, 'life')[2])),
            // Tài sản ròng so với số năm thu nhập nên có ở độ tuổi này.
            net: () => Math.min(10, 10 * mid(a, 'net') / (income * 12) / mid(a, 'age'))
        };
        const scoreOf = (sectionId) => average(SECTIONS.find((s) => s.id === sectionId).questions
            .filter((q) => q.weight && a[q.id] !== undefined)
            .map((q) => [special[q.id] ? special[q.id]() : pick(a, q.id)[2], q.weight]));
        const s = { cash: scoreOf('cash'), reserve: scoreOf('reserve'), debt: scoreOf('debt'), protect: scoreOf('protect'), assets: scoreOf('assets') };
        s.future = average([
            [goal ? Math.min(10, goal.ratio * 10) : 0, 35],
            [a.edu === undefined ? null : pick(a, 'edu')[2], BY_ID.edu.weight],
            [pick(a, 'retirePlan')[2], BY_ID.retirePlan.weight]
        ]);
        s.habit = scoreOf('habit');
        const repeatLeverage = a.loss === 'lever' && margin || a.drop === 'avg';
        if (repeatLeverage) s.habit = Math.min(s.habit, 3);

        // ---- Câu trả lời mâu thuẫn: ghi chú và câu cần hỏi lại ----
        const doubts = [];
        const doubt = (when, note, ask) => { if (when) doubts.push({ note, ask }); };
        doubt(a.surplus === '50' && a.withdraw !== 'no', 'Khai dư trên 40% nhưng vẫn phải rút tiết kiệm hoặc vay để chi', 'Phần dư trên 40% mỗi tháng thực tế đang đi đâu?');
        doubt(a.life === 'no' && ['7', '12', '20'].includes(a.premium), `Không có bảo hiểm nhân thọ nhưng khai phí bảo hiểm ${lower(label(a, 'premium'))} thu nhập`, `Khoản phí ${lower(label(a, 'premium'))} đang đóng là hợp đồng gì?`);
        doubt(a.life !== 'no' && a.premium === '0', 'Có bảo hiểm nhân thọ nhưng khai không đóng phí', 'Hợp đồng nhân thọ còn hiệu lực không, ai đang đóng phí?');
        doubt(noDebt && a.ratio !== '0', 'Chọn không có nợ nhưng vẫn khai tiền trả nợ hằng tháng', 'Khoản trả nợ hằng tháng là cho khoản vay nào?');
        doubt(!noDebt && a.ratio === '0', 'Có nợ nhưng khai không phải trả hằng tháng', 'Các khoản nợ hiện tại trả gốc, lãi khi nào?');
        doubt(['6', '12'].includes(a.months) && ['loan', 'none', 'family'].includes(a.source), 'Khai dự phòng từ 6 tháng nhưng cần tiền gấp vẫn phải vay mượn', 'Quỹ dự phòng đang để ở đâu, có rút được ngay không?');
        doubt(goal && a.goalMonthly > income, `Khai để dành ${num(a.goalMonthly)} triệu/tháng cho mục tiêu, cao hơn thu nhập ước tính`, 'Số để dành mỗi tháng cho mục tiêu lấy từ nguồn nào?');
        doubt(goal && a.goalMonthly <= income && a.goalMonthly > surplus * 1.5 + 1, `Khai để dành ${num(a.goalMonthly)} triệu/tháng cho mục tiêu, cao hơn phần thu nhập còn dư`, 'Số để dành mỗi tháng cho mục tiêu lấy từ nguồn nào?');
        doubt(a.net === 'neg' && ['40', '60'].includes(a.passive), 'Tài sản ròng âm nhưng thu nhập thụ động từ 30%', 'Thu nhập thụ động đến từ đâu?');
        const unsure = (id) => doubts.some((d) => d.note.includes(id)) ? ' (Thiếu dữ liệu kiểm chứng)' : '';

        // ---- Rủi ro: mức nặng, trụ cột, bước xử lý (tier 1 khẩn cấp, 2 phòng thủ, 3 mục tiêu) ----
        const issues = [];
        const issue = (when, severity, tier, risk, action) => { if (when) issues.push({ severity, tier, risk, action }); };
        const thin = ['0', '1'].includes(a.months);
        issue(has(a, 'debts', 'app'), 100, 1, 'Đang vay ứng dụng hoặc vay nóng: lãi cao, nợ dễ phình nhanh.', 'Dồn tiền trả hết vay ứng dụng, vay nóng trước; không vay mới để trả nợ cũ');
        issue(a.late === 'often', 95, 1, 'Trễ hạn trả nợ từ 3 lần trong 12 tháng: ảnh hưởng lịch sử tín dụng.', 'Liên hệ bên cho vay để cơ cấu lại lịch trả; đặt trả nợ tự động');
        issue(a.ratio === '60', 92, 1, 'Trả nợ hơn một nửa thu nhập: chỉ cần giảm thu nhập là mất khả năng trả.', 'Đàm phán giãn kỳ hạn hoặc bán bớt tài sản để đưa tiền trả nợ xuống dưới 30% thu nhập');
        issue(margin && thin, 90, 1, 'Dùng margin khi dự phòng mỏng: thị trường giảm có thể bị bán giải chấp.', 'Đưa dư nợ margin về 0 trong 3 tháng');
        issue(a.surplus === '0', 86, 1, 'Chi bằng hoặc vượt thu nhập: không có tiền để xử lý các phần còn lại.', 'Ghi chép 30 ngày, cắt các khoản không thiết yếu để dư ít nhất 10% thu nhập');
        issue(['some', 'min'].includes(a.card), a.card === 'min' ? 84 : 77, 1, 'Nợ thẻ tín dụng quay vòng: chịu lãi cao trên phần chưa trả.', 'Tất toán dư nợ thẻ, từ nay trả đủ mỗi kỳ');
        issue(repeatLeverage && !margin, 82, 1, 'Từng lỗ vì đòn bẩy hoặc sẵn sàng vay để mua thêm khi giá giảm.', 'Ngừng dùng tiền vay để đầu tư');
        issue(a.months === '0' || a.months === '1', a.months === '0' ? 85 : 75, 2, `Dự phòng chỉ ${lower(label(a, 'months'))}${dependents ? ' trong khi có người phụ thuộc' : ''}.`, `Xây quỹ dự phòng ${reserveMonths} tháng chi tiêu (khoảng ${money(reserveNeed)})`);
        issue(dependents && ['no', 'low', 'unknown'].includes(a.life), a.life === 'no' ? 79 : 56, 2,
            a.life === 'no' ? 'Người thu nhập chính không có bảo hiểm nhân thọ khi còn người phụ thuộc.' : 'Mức bảo vệ của người thu nhập chính thấp hoặc chưa rõ.',
            `Cân nhắc bảo hiểm tử kỳ với mức chi trả khoảng ${money(cover)} (10 năm thu nhập) cho người thu nhập chính`);
        issue(a.health === 'no', 78, 2, 'Không có bảo hiểm y tế: một lần nằm viện có thể dùng hết tiền tiết kiệm.', 'Tham gia BHYT ngay');
        issue(a.health === 'basic', 42, 2, 'Chỉ có BHYT: chi phí điều trị ngoài danh mục phải tự trả.', 'Cân nhắc thêm bảo hiểm sức khỏe khi đã có quỹ dự phòng');
        issue(['stock', 'crypto'].includes(a.main) && ['70', '90'].includes(a.share), 74, 3, `Phần lớn tài sản nằm ở ${asset}, giá biến động mạnh.`, `Đặt mức trần cho ${asset} và giảm dần về mức đó`);
        issue(a.ratio === '40', 72, 1, 'Trả nợ 30–50% thu nhập: ít chỗ xoay khi có biến cố.', 'Không vay thêm; trả bớt khoản lãi cao nhất để đưa tiền trả nợ xuống dưới 30% thu nhập');
        issue(a.share === '90' && !['stock', 'crypto', 'deposit'].includes(a.main) || a.liquid === '3' && a.main !== 'none', 68, 3,
            a.share === '90' ? `Trên 80% tài sản là ${asset}: cần tiền gấp khó bán nhanh.` : 'Dưới 5% tài sản đổi được thành tiền trong 1 tuần.',
            'Hướng phần để dành mới vào tài sản dễ chuyển thành tiền, đưa tỷ lệ này lên ít nhất 15%');
        issue(a.withdraw === 'often', 65, 1, 'Thường xuyên rút tiết kiệm hoặc vay để chi tiêu.', 'Tách tài khoản chi tiêu và tiết kiệm; chuyển tiền để dành ngay khi nhận lương');
        issue(margin && !thin, 60, 1, 'Đang dùng margin: lỗ được khuếch đại khi thị trường giảm.', 'Giảm dần dư nợ margin và đặt giới hạn rõ ràng');
        issue(a.late === 'some', 58, 1, 'Có lần trả nợ trễ hạn trong 12 tháng qua.', 'Đặt trả nợ tự động để không trễ hạn');
        issue(['tip', 'fomo'].includes(a.basis), 57, 3, 'Đầu tư theo lời giới thiệu hoặc theo đà tăng giá.', 'Viết sẵn nguyên tắc đầu tư: lý do mua, tỷ trọng, khi nào bán');
        issue(['no', 'guess'].includes(a.retirePlan) && a.job !== 'retired', ['45', '55'].includes(a.age) ? 73 : a.retireAge === '45' ? 63 : 50, 3,
            a.retireAge === '45' ? 'Muốn nghỉ hưu trước 50 nhưng chưa có kế hoạch tiền.' : 'Chưa có kế hoạch tiền cho lúc nghỉ hưu.',
            `Lập kế hoạch hưu trí; giữ mức chi hiện nay cần khoảng ${money(retireNeed)} theo quy tắc rút 4%`);
        issue(['no', 'idea'].includes(a.edu), 48, 3, 'Chưa để riêng tiền học cho con.', 'Mở quỹ học tập riêng cho con');
        issue(goal && goal.ratio < 0.7, 46, 3, goal && `Mục tiêu ${goalName} mới đạt khoảng ${num(goal.ratio * 100, 0)}% theo cách để dành hiện tại.`,
            goal && `Mục tiêu ${goalName} cần khoảng ${money(goal.monthly)}/tháng${goal.monthly > surplus ? ', cao hơn phần dư hiện có nên cần giãn thời hạn hoặc giảm số tiền' : ''}`);
        issue(a.social === 'no', 40, 2, 'Không đóng bảo hiểm xã hội: sẽ không có lương hưu cơ bản.', 'Tìm hiểu BHXH tự nguyện');
        issue(!goal, 30, 3, 'Chưa xác định mục tiêu tài chính.', 'Chọn một mục tiêu, ghi rõ số tiền và thời hạn');
        issues.sort((x, y) => y.severity - x.severity);

        // ---- Điểm mạnh ----
        const strengths = [
            [['30', '50'].includes(a.surplus) && a.withdraw === 'no', `Để dành được ${lower(label(a, 'surplus'))} thu nhập mỗi tháng.`],
            [['6', '12'].includes(a.months), `Quỹ dự phòng ${lower(label(a, 'months'))}.`],
            [noDebt && a.ratio === '0', 'Không có nợ.'],
            [['2', '5', '15'].includes(a.net), `Tài sản ròng ${lower(label(a, 'net'))}${['20', '40', '60'].includes(a.passive) ? `, có thu nhập thụ động ${lower(label(a, 'passive'))}` : ''}.`],
            [dependents && ['mid', 'high'].includes(a.life), 'Người thu nhập chính đã có mức bảo vệ đáng kể.'],
            [a.retirePlan === 'doing', 'Đang tích lũy hưu trí theo kế hoạch.'],
            [goal && goal.ratio >= 1, `Đang đi đúng tiến độ cho mục tiêu ${goalName}.`],
            [a.stable === 'yes', `Thu nhập ổn định${['company', 'private'].includes(a.health) ? ', có bảo hiểm sức khỏe ngoài BHYT' : ''}.`],
            [!noDebt && ['full', 'na'].includes(a.card) && a.late === 'no' && ['5', '20'].includes(a.ratio), 'Kiểm soát nợ tốt, trả đúng hạn.'],
            [s.habit >= 7, 'Quyết định tiền bạc có kế hoạch, ít cảm tính.'],
            [a.track === 'yes', 'Có thói quen theo dõi chi tiêu.']
        ].filter(([ok]) => ok).map(([, t]) => t).slice(0, 3);
        if (!strengths.length) strengths.push('Đã chủ động nhìn lại tài chính của mình, đây là bước khởi đầu cần thiết.');

        // ---- Lộ trình ----
        const step = (tier, fallback) => {
            const list = issues.filter((i) => i.tier === tier).slice(0, 2).map((i) => i.action);
            return (list.length ? list.map((t, i) => (i ? lower(t) : t)).join('; ') : fallback) + '.';
        };
        const roadmap = [
            { title: 'Ưu tiên 1 - Khẩn cấp', text: step(1, 'Không có việc khẩn cấp; giữ thói quen trả nợ đúng hạn và để dành đều') },
            { title: 'Ưu tiên 2 - Phòng thủ / Tối ưu', text: step(2, 'Lớp bảo vệ đã khá đủ; rà soát quỹ dự phòng và hợp đồng bảo hiểm mỗi năm một lần') },
            { title: 'Ưu tiên 3 - Tăng trưởng / Mục tiêu', text: step(3, 'Tiếp tục kế hoạch hiện tại; đánh giá lại tiến độ mục tiêu sau 6 tháng') },
            { title: 'Điểm cần làm rõ khi tư vấn 1-1', text: doubts.length ? doubts.slice(0, 3).map((d) => d.ask).join(' ') : 'Trong 12 tháng tới có khoản chi lớn hoặc thay đổi thu nhập nào chưa được tính?' }
        ];

        // ---- Nhận định nhanh ----
        const debtNames = a.debts.map((d) => lower(BY_ID.debts.options.find((o) => o[0] === d)[1])).join(', ');
        const pillars = [
            ['cash', 'Dòng tiền', a.surplus === '0' ? 'Chi hết hoặc vượt thu nhập' : `Dư ${lower(label(a, 'surplus'))} thu nhập${a.withdraw === 'no' ? '' : ' nhưng có lúc phải rút tiết kiệm hoặc vay để chi'}`, unsure('Khai dư')],
            ['reserve', 'Dự phòng', `Đủ sống ${lower(label(a, 'months'))}${dependents ? ', gia đình có người phụ thuộc' : ''}; mức nên có là ${reserveMonths} tháng`, unsure('Khai dự phòng')],
            ['debt', 'Nợ', noDebt && a.ratio === '0' ? `Không có nợ${['some', 'min'].includes(a.card) ? ' vay, nhưng thẻ tín dụng còn quay vòng' : ''}` : `Trả nợ ${lower(label(a, 'ratio'))} thu nhập${noDebt ? '' : `; gồm ${debtNames}`}${['some', 'min'].includes(a.card) ? '; thẻ tín dụng quay vòng' : ''}`, unsure('nợ nhưng')],
            ['protect', 'Bảo vệ', `Nhân thọ: ${lower(label(a, 'life'))}; ${label(a, 'health').replace(/^(Không|Chỉ)/, (m) => m.toLowerCase() === 'không' ? 'y tế: không' : 'chỉ')}${a.social === 'low' ? '; BHXH thấp hơn lương' : a.social === 'no' ? '; không đóng BHXH' : ''}`, unsure('nhân thọ')],
            ['assets', 'Tài sản', `Tài sản ròng ${lower(label(a, 'net'))}${a.main === 'none' ? '' : `; ${asset} chiếm ${lower(label(a, 'share'))}`}; phần đổi nhanh ra tiền ${lower(label(a, 'liquid'))}`, unsure('Tài sản ròng')],
            ['future', 'Hưu trí & Mục tiêu', `${goal ? `${label(a, 'goal')} ${money(goal.need)} sau ${num(a.goalYears)} năm: dự kiến đạt ${num(Math.min(999, goal.ratio * 100), 0)}%` : 'Chưa có mục tiêu cụ thể'}; hưu trí: ${lower(label(a, 'retirePlan'))}`, unsure('cho mục tiêu')],
            ['habit', 'Hành vi', `Khi giá giảm: ${lower(label(a, 'drop'))}; đầu tư theo: ${lower(label(a, 'basis'))}${repeatLeverage ? '; lặp lại rủi ro đòn bẩy' : ''}`, '']
        ].map(([id, name, note, flag]) => ({ id, name, score: s[id], color: color(s[id]), bars: Math.round(s[id]), note: note + flag + '.' }));

        const total = round1(pillars.reduce((t, p) => t + p.score, 0) / pillars.length);
        const sorted = [...pillars].sort((x, y) => x.score - y.score);
        const others = [has(a, 'dependents', 'parents') && 'cha mẹ', has(a, 'dependents', 'relatives') && 'người thân khác'].filter(Boolean);
        const family = [label(a, 'marital'), hasKids(a) ? `${lower(label(a, 'kids'))} (nhỏ nhất ${lower(label(a, 'youngest'))})` : 'chưa có con', others.length && `chu cấp ${others.join(' và ')}`].filter(Boolean).join(', ');
        const weak = sorted.filter((p) => p.score < 7).slice(0, 2).map((p) => `${p.name} (${score1(p.score)})`);
        const best = sorted[sorted.length - 1];
        const overview = [
            `Gia đình thu nhập ${lower(label(a, 'income'))} mỗi tháng, tài sản ròng ${lower(label(a, 'net'))}${dependents ? ', có người phụ thuộc' : ''}.`,
            best.score >= 4 ? `Phần tốt nhất là ${best.name} (${score1(best.score)}).` : 'Cả 7 trụ cột đều cần được củng cố.',
            weak.length ? `Cần chú ý nhất: ${weak.join(' và ')}.` : 'Không có trụ cột nào dưới mức tốt.',
            issues[0] && issues[0].severity >= 60 ? `Rủi ro lớn nhất: ${lower(issues[0].risk)}` : ''
        ].filter(Boolean).join(' ');

        return {
            name: a.name.trim(), profile: `${label(a, 'age')} / ${label(a, 'job')}`, family, overview,
            total, totalText: score1(total), totalColor: color(total),
            totalLabel: total >= 7 ? 'Vững vàng' : total >= 4 ? 'Cần củng cố' : 'Cần xử lý sớm',
            pillars: pillars.map((p) => ({ ...p, scoreText: score1(p.score) })),
            strengths, risks: issues.slice(0, 3).map((i) => i.risk), roadmap, notes: doubts.map((d) => d.note)
        };
    }

    return { SECTIONS, visible, validate, clean, buildReport, projectGoal };
});
