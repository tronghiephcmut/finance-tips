(function () {
    const { SECTIONS, visible, validate, buildReport } = window.Assessment;
    const DRAFT = 'finai-assessment-draft';
    const app = document.getElementById('app');
    let answers = {}, step = 0;

    // Bản nháp chỉ nằm trong tab này và mất khi đóng tab.
    try {
        const d = JSON.parse(sessionStorage.getItem(DRAFT) || 'null');
        if (d) ({ answers, step } = d);
    } catch { /* bản nháp hỏng thì làm lại từ đầu */ }
    // Trình duyệt chặn bộ nhớ tạm (vd chặn cookie) thì vẫn làm bài được, chỉ không giữ bản nháp.
    const keep = () => { try { sessionStorage.setItem(DRAFT, JSON.stringify({ answers, step })); } catch { /* bỏ qua */ } };

    // Tạo phần tử bằng textContent nên tên người học không thể chèn mã vào trang.
    function el(tag, props = {}, ...children) {
        const { data, ...rest } = props;
        const node = Object.assign(document.createElement(tag), rest);
        for (const [k, v] of Object.entries(data || {})) node.setAttribute(k, v);
        node.append(...children.flat().filter((c) => c !== null && c !== undefined && c !== false));
        return node;
    }
    function show(isReport, ...nodes) {
        document.body.className = isReport ? 'report-page' : '';
        app.replaceChildren(...nodes);
        window.scrollTo(0, 0);
    }
    const button = (text, onclick, className = '') => el('button', { type: 'button', textContent: text, onclick, className });

    function start() {
        const started = Object.keys(answers).length > 0;
        const count = SECTIONS.reduce((n, s) => n + s.questions.length, 0);
        document.title = 'Đánh giá sức khỏe tài chính cá nhân';
        show(false, el('section', { className: 'card' },
            el('h1', { textContent: 'Đánh giá sức khỏe tài chính cá nhân' }),
            el('p', { textContent: `Tối đa ${count} câu, khoảng 10 phút. Trả lời xong bạn nhận báo cáo một trang gồm điểm 7 trụ cột, rủi ro chính và việc nên làm trong 3–12 tháng tới.` }),
            el('p', { className: 'muted', textContent: 'Bạn chỉ cần ước lượng theo khoảng, không cần số tài khoản hay số dư chính xác. Câu trả lời chỉ nằm trong trình duyệt này, không gửi đi đâu và mất khi đóng trang, nên hãy lưu báo cáo thành PDF.' }),
            el('div', { className: 'actions' },
                button(started ? 'Làm tiếp' : 'Bắt đầu', () => form(), 'primary'),
                started && button('Làm lại từ đầu', reset))));
    }

    function reset() {
        answers = {}; step = 0;
        keep();
        start();
    }

    function question(q, errors) {
        const error = el('p', { className: 'error', id: 'err-' + q.id, textContent: errors[q.id] || '' });
        const describe = { 'aria-describedby': 'err-' + q.id };
        if (q.type === 'text' || q.type === 'number') {
            const isNumber = q.type === 'number';
            const input = el('input', { type: 'text', id: 'q-' + q.id, className: isNumber ? 'number' : '', maxLength: q.max && !isNumber ? q.max : 20, data: { ...describe, ...(isNumber ? { inputmode: 'decimal' } : { autocomplete: 'name' }) } });
            const v = answers[q.id];
            input.value = v === undefined || v === null ? '' : isNumber ? String(v).replace('.', ',') : v;
            input.oninput = () => {
                if (isNumber) {
                    const raw = input.value.trim().replace(',', '.');
                    if (/^\d+(\.\d+)?$/.test(raw)) answers[q.id] = Number(raw);
                    else delete answers[q.id];
                } else answers[q.id] = input.value;
                keep();
            };
            return el('fieldset', { data: { 'data-q': q.id } }, el('label', { className: 'label', htmlFor: input.id, textContent: q.text }),
                q.hint && el('p', { className: 'hint', textContent: q.hint }), input, q.unit && el('span', { className: 'unit', textContent: q.unit }), error);
        }
        const many = q.type === 'many';
        const options = q.options.map(([value, text]) => {
            const input = el('input', { type: many ? 'checkbox' : 'radio', name: q.id, value });
            input.checked = many ? (answers[q.id] || []).includes(value) : answers[q.id] === value;
            input.onchange = () => {
                if (many) {
                    // "Không" và các ý khác loại trừ nhau.
                    const rest = (answers[q.id] || []).filter((x) => x !== value && (value === 'none' ? false : x !== 'none'));
                    answers[q.id] = input.checked ? [...rest, value] : rest;
                    options.forEach((o) => { const i = o.querySelector('input'); i.checked = answers[q.id].includes(i.value); });
                } else answers[q.id] = value;
                keep();
                refreshVisible();
            };
            return el('label', {}, input, text);
        });
        return el('fieldset', { data: { 'data-q': q.id, ...describe } }, el('legend', { textContent: q.text }),
            (q.hint || many) && el('p', { className: 'hint', textContent: q.hint || 'Có thể chọn nhiều ý.' }), el('div', { className: 'options' }, options), error);
    }

    function refreshVisible() {
        SECTIONS[step].questions.forEach((q) => { app.querySelector(`[data-q="${q.id}"]`).hidden = !visible(q, answers); });
    }

    function form(errors = {}) {
        const s = SECTIONS[step], last = step === SECTIONS.length - 1;
        keep();
        const node = el('form', { className: 'card', noValidate: true },
            el('p', { className: 'muted', textContent: `Phần ${step + 1}/${SECTIONS.length}` }),
            el('progress', { max: SECTIONS.length, value: step + 1, data: { 'aria-label': 'Tiến độ' } }),
            el('h1', { textContent: s.title }), s.intro && el('p', { className: 'muted', textContent: s.intro }),
            s.questions.map((q) => question(q, errors)),
            el('div', { className: 'actions' },
                button('Quay lại', () => { if (step) { step--; form(); } else start(); }),
                el('button', { type: 'submit', className: 'primary push', textContent: last ? 'Xem báo cáo' : 'Tiếp tục' })));
        node.onsubmit = (e) => {
            e.preventDefault();
            const bad = validate(answers, s.id);
            s.questions.forEach((q) => { app.querySelector('#err-' + q.id).textContent = bad[q.id] || ''; });
            const first = Object.keys(bad)[0];
            if (first) {
                const target = app.querySelector(`[data-q="${first}"]`);
                target.scrollIntoView({ block: 'center' });
                target.querySelector('input').focus({ preventScroll: true });
                return;
            }
            if (!last) { step++; return form(); }
            // Đổi câu trước có thể làm hiện thêm câu ở phần khác: quay về phần còn thiếu.
            const all = validate(answers);
            const missing = SECTIONS.findIndex((x) => x.questions.some((q) => all[q.id]));
            if (missing >= 0) { step = missing; return form(all); }
            report();
        };
        show(false, node);
        refreshVisible();
    }

    async function savePdf(e) {
        const btn = e.currentTarget, status = document.getElementById('pdf-status'), name = document.title + '.pdf';
        btn.disabled = true;
        status.className = 'muted';
        status.textContent = 'Đang tạo file PDF…';
        try {
            const url = await window.ReportPdf.download(app.querySelector('.report'), name);
            status.replaceChildren(`Đã tạo ${name}, xem trong thư mục Tải xuống. Không thấy file? `, el('a', { href: url, target: '_blank', textContent: 'Mở PDF tại đây' }));
        } catch (err) {
            status.className = 'error';
            status.textContent = `Không tạo được PDF (${err.message}). Hãy bấm In rồi chọn "Lưu dưới dạng PDF", hoặc mở trang bằng Chrome.`;
        } finally { btn.disabled = false; }
    }

    function report() {
        const r = buildReport(answers);
        const who = (label, value) => [el('b', { textContent: label + ': ' }), value];
        const plain = r.name.normalize('NFD').replace(/\p{M}/gu, '').replace(/đ/g, 'd').replace(/Đ/g, 'D').replace(/[^A-Za-z0-9]+/g, '_').replace(/^_|_$/g, '');
        document.title = `${plain || 'Bao_cao'}_suc_khoe_tai_chinh`; // thành tên file PDF
        const list = (items) => el('ul', {}, items.map((t) => el('li', { textContent: t })));
        show(true,
            el('div', { className: 'toolbar' },
                button('Tải file PDF', savePdf, 'primary'),
                button('In', () => window.print()),
                button('Sửa câu trả lời', () => { step = 0; form(); }),
                button('Làm bài mới', () => { if (confirm('Xóa câu trả lời hiện tại để làm bài mới? Hãy lưu PDF trước nếu cần.')) reset(); }),
                el('p', { id: 'pdf-status', data: { role: 'status' } })),
            el('article', { className: 'report' },
                el('h1', { textContent: 'BÁO CÁO SỨC KHỎE TÀI CHÍNH CÁ NHÂN' }),
                el('p', { className: 'who' }, ...who('Người học', r.name), '  |  ', ...who('Độ tuổi/Nghề nghiệp', r.profile), '  |  ', ...who('Tình trạng gia đình', r.family), '  |  ', ...who('Ngày', new Date().toLocaleDateString('vi-VN'))),
                el('p', { className: 'overview' }, el('b', { className: 'navy', textContent: 'Đánh giá tổng quan: ' }), r.overview),
                el('h2', { textContent: '1. DASHBOARD SỨC KHỎE TÀI CHÍNH (7 TRỤ CỘT)' }),
                el('div', { className: 'total' }, 'ĐIỂM TỔNG QUÁT', el('strong', { textContent: `${r.totalText} / 10` }), el('span', { className: 'pill ' + r.totalColor, textContent: r.totalLabel })),
                el('table', {}, el('thead', {}, el('tr', {}, ['Trụ cột tài chính', 'Điểm', 'Thước đo', 'Nhận định nhanh'].map((t) => el('th', { textContent: t })))),
                    el('tbody', {}, r.pillars.map((p, i) => el('tr', {}, el('td', { textContent: `${i + 1}. ${p.name}` }), el('td', { textContent: p.scoreText }),
                        el('td', {}, el('div', { className: 'bars ' + p.color, data: { 'aria-hidden': 'true' } }, Array.from({ length: 10 }, (_, n) => el('i', { className: n < p.bars ? 'on' : '' })))),
                        el('td', { textContent: p.note }))))),
                el('h2', { textContent: '2. ĐIỂM SÁNG & RỦI RO TRỌNG YẾU' }),
                el('b', { className: 'navy', textContent: 'Điểm mạnh (Đòn bẩy hiện có):' }), list(r.strengths),
                el('b', { className: 'navy', textContent: 'Điểm yếu nguy hiểm (Red Flags):' }), list(r.risks.length ? r.risks : ['Chưa thấy rủi ro lớn từ câu trả lời.']),
                el('h2', { textContent: '3. LỘ TRÌNH CẢI THIỆN ƯU TIÊN (3–12 THÁNG TỚI)' }),
                el('ol', {}, r.roadmap.map((x) => el('li', {}, el('b', { className: 'navy', textContent: `[${x.title}]: ` }), x.text))),
                r.notes.length > 0 && el('p', { className: 'notes', textContent: `Ghi chú dữ liệu: ${r.notes.join('. ')}. Thiếu dữ liệu kiểm chứng.` }),
                el('p', { className: 'foot', textContent: 'Điểm tính từ câu trả lời theo thang chuẩn hóa 0–10, điểm tổng là trung bình cộng 7 trụ cột; số tiền ước tính theo trung điểm khoảng đã chọn, giả định lợi suất 6%/năm, quy tắc rút 4%, chưa tính lạm phát. Thang màu: xanh ≥7, vàng 4–6,9, đỏ <4. Báo cáo dùng cho mục đích học tập, không phải khuyến nghị mua bán sản phẩm tài chính; hãy trao đổi với chuyên gia trước khi quyết định.' })));
    }

    start();
})();
