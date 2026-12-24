// Chạy: node --test danh-gia.test.js (check.py cũng gọi file này). Hồ sơ đều là người hư cấu.
const test = require('node:test');
const assert = require('node:assert/strict');
const A = require('./danh-gia-core.js');

const risky = { name: 'Học viên <b>Mẫu</b>', age: '35', job: 'salary', marital: 'married', kids: '3', youngest: '6', dependents: ['parents', 'relatives'], income: '20', surplus: '50', withdraw: 'some', stable: 'yes', track: 'some', months: '1', source: 'loan', debts: ['margin'], ratio: '5', card: 'some', late: 'no', life: 'no', premium: '7', health: 'company', social: 'low', net: '5', main: 'land', share: '90', liquid: '3', passive: '20', goal: 'abroad', goalAmount: 5, goalYears: 8, goalSaved: 0.2, goalMonthly: 5, edu: 'no', retireAge: '45', retirePlan: 'no', drop: 'part', basis: 'self', loss: 'lever', impulse: 'think' };
const strong = { name: 'B', age: '25', job: 'salary', marital: 'single', kids: '0', dependents: ['none'], income: '40', surplus: '30', withdraw: 'no', stable: 'yes', track: 'yes', months: '6', source: 'cash', debts: ['none'], ratio: '0', card: 'full', late: 'no', life: 'no', premium: '3', health: 'private', social: 'full', net: '05', main: 'stock', share: '50', liquid: '40', passive: '5', goal: 'wealth', goalAmount: 1, goalYears: 5, goalSaved: 0.3, goalMonthly: 10, retireAge: '58', retirePlan: 'doing', drop: 'hold', basis: 'plan', loss: 'no', impulse: 'plan' };

test('điểm, màu và rủi ro của hai hồ sơ trái ngược', () => {
    const r = A.buildReport(risky), g = A.buildReport(strong);
    assert.equal(r.totalLabel, 'Cần củng cố');
    assert.equal(r.total, Math.round(r.pillars.reduce((t, p) => t + p.score, 0) / 7 * 10) / 10);
    assert.match(r.risks[0], /margin/i);
    assert.match(r.roadmap[0].text, /margin.*thẻ/);
    assert.equal(r.notes.length, 2);
    assert.equal(g.totalLabel, 'Vững vàng');
    assert.equal(g.notes.length, 0);
    assert.ok(g.pillars.find((p) => p.id === 'protect').score >= 7, 'độc thân, không ai phụ thuộc thì không bị trừ nặng vì thiếu nhân thọ');
});
test('dự phóng mục tiêu khớp công thức lãi kép', () => {
    const p = A.projectGoal({ goal: 'house', goalAmount: 1, goalYears: 1, goalSaved: 0.5, goalMonthly: 10 });
    assert.ok(Math.abs(p.have - (530 + 120)) < 1e-6);
    assert.ok(Math.abs(p.monthly - 470 / 12) < 1e-6);
});
test('mọi tổ hợp ngẫu nhiên đều ra báo cáo hợp lệ, điểm trong 0–10', () => {
    let seed = 7;
    const rnd = (n) => { seed = (seed * 1103515245 + 12345) % 2147483648; return Math.floor(seed / 2147483648 * n); };
    for (let i = 0; i < 5000; i++) {
        const a = { name: 'X' };
        for (const s of A.SECTIONS) for (const q of s.questions) {
            if (q.type === 'one') a[q.id] = q.options[rnd(q.options.length)][0];
            if (q.type === 'many') { const k = q.options[rnd(q.options.length)][0]; a[q.id] = k === 'none' ? ['none'] : [...new Set([k, q.options[1 + rnd(q.options.length - 1)][0]])]; }
            if (q.type === 'number') a[q.id] = q.min + rnd(20);
        }
        const r = A.buildReport(a), text = JSON.stringify(r);
        assert.ok(r.pillars.every((p) => p.score >= 0 && p.score <= 10) && r.strengths.length && r.roadmap.length === 4);
        assert.ok(!/undefined|NaN|Infinity|null|\.\.|false/.test(text), text);
    }
});
test('từ chối bài thiếu, sai kiểu, sai lựa chọn', () => {
    for (const bad of [{ name: '' }, { goalAmount: '5' }, { age: 'xx' }, { debts: ['none', 'app'] }, { debts: 'app' }, { goalYears: Infinity }]) {
        assert.throws(() => A.buildReport({ ...risky, ...bad }), (e) => Object.keys(e.fields)[0] === Object.keys(bad)[0]);
    }
});
