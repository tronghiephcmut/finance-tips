/**
 * Tạo file PDF một trang A4 ngay trong trình duyệt, không cần hộp thoại in và không cần thư viện.
 * Dựng lại báo cáo ở khổ A4 trong khung ẩn, vẽ lên canvas, rồi gói ảnh vào PDF. Chữ trong file là ảnh.
 * Chỉ vẽ những gì báo cáo đang dùng: nền, viền trái/dưới, chữ, dấu đầu dòng.
 */
window.ReportPdf = (function () {
    const PAGE = [595.28, 841.89]; // A4, đơn vị point
    const SCALE = 2.5;             // khoảng 240 điểm ảnh mỗi inch

    async function frameWith(report) {
        const frame = document.createElement('iframe');
        frame.setAttribute('aria-hidden', 'true');
        frame.style.cssText = 'position:fixed;left:-10000px;top:0;width:210mm;height:297mm;border:0';
        const links = [...document.querySelectorAll('link[rel=stylesheet]')].map((l) => l.outerHTML).join('');
        const loaded = new Promise((ok) => { frame.onload = ok; setTimeout(ok, 8000); }); // mạng chậm thì dùng phông có sẵn
        frame.srcdoc = `<!DOCTYPE html><html lang="vi"><head><base href="${document.baseURI.replace(/"/g, '%22')}">${links}</head><body>${report.outerHTML}</body></html>`;
        document.body.append(frame);
        await loaded;
        await Promise.race([frame.contentDocument.fonts.ready, new Promise((ok) => setTimeout(ok, 4000))]);
        return frame;
    }

    function draw(doc) {
        const win = doc.defaultView, root = doc.querySelector('.report'), box = root.getBoundingClientRect();
        const canvas = doc.createElement('canvas');
        canvas.width = Math.round(box.width * SCALE);
        canvas.height = Math.round(box.height * SCALE);
        const g = canvas.getContext('2d');
        g.scale(SCALE, SCALE);
        g.translate(-box.left, -box.top);
        g.fillStyle = '#fff';
        g.fillRect(box.left, box.top, box.width, box.height);

        const useFont = (st) => { g.font = `${st.fontStyle} ${st.fontWeight} ${st.fontSize} ${st.fontFamily}`; g.fillStyle = st.color; };
        const baseline = (r) => { const m = g.measureText('Ấg'); return r.top + (r.height - m.fontBoundingBoxAscent - m.fontBoundingBoxDescent) / 2 + m.fontBoundingBoxAscent; };

        function element(el) {
            const st = win.getComputedStyle(el), r = el.getBoundingClientRect();
            if (st.backgroundColor !== 'rgba(0, 0, 0, 0)') {
                const radius = Math.min(parseFloat(st.borderTopLeftRadius) || 0, r.height / 2);
                g.fillStyle = st.backgroundColor;
                g.beginPath();
                g.moveTo(r.left + radius, r.top);
                g.arcTo(r.right, r.top, r.right, r.bottom, radius);
                g.arcTo(r.right, r.bottom, r.left, r.bottom, radius);
                g.arcTo(r.left, r.bottom, r.left, r.top, radius);
                g.arcTo(r.left, r.top, r.right, r.top, radius);
                g.fill();
            }
            const left = parseFloat(st.borderLeftWidth), bottom = parseFloat(st.borderBottomWidth), top = parseFloat(st.borderTopWidth);
            if (left) { g.fillStyle = st.borderLeftColor; g.fillRect(r.left, r.top, left, r.height); }
            if (bottom) { g.fillStyle = st.borderBottomColor; g.fillRect(r.left, r.bottom - bottom, r.width, bottom); }
            if (top) { g.fillStyle = st.borderTopColor; g.fillRect(r.left, r.top, r.width, top); }
            for (const node of el.childNodes) {
                if (node.nodeType === 1) element(node);
                if (node.nodeType === 3) text(node, st);
            }
            if (el.tagName === 'LI') {
                const range = doc.createRange();
                range.selectNodeContents(el);
                const first = range.getClientRects()[0];
                const mark = el.parentNode.tagName === 'OL' ? [...el.parentNode.children].indexOf(el) + 1 + '.' : '•';
                useFont(st);
                g.fillText(mark, r.left - g.measureText(mark).width - 5, baseline(first));
            }
        }
        // Vẽ từng từ đúng chỗ trình duyệt đã xếp, nên xuống dòng giống hệt trên màn hình.
        function text(node, st) {
            useFont(st);
            const range = doc.createRange();
            for (const word of node.data.matchAll(/\S+/g)) {
                range.setStart(node, word.index);
                range.setEnd(node, word.index + word[0].length);
                const rects = [...range.getClientRects()].filter((r) => r.width);
                if (rects.length === 1) g.fillText(word[0], rects[0].left, baseline(rects[0]));
                else for (let i = 0; i < word[0].length; i++) { // từ bị ngắt giữa chừng
                    range.setStart(node, word.index + i);
                    range.setEnd(node, word.index + i + 1);
                    const r = range.getBoundingClientRect();
                    g.fillText(word[0][i], r.left, baseline(r));
                }
            }
        }
        element(root);
        return canvas;
    }

    function pdf(jpeg, w, h) {
        const enc = new TextEncoder(), parts = [], offsets = [];
        let size = 0;
        const add = (x) => { const b = typeof x === 'string' ? enc.encode(x) : x; parts.push(b); size += b.length; };
        const obj = (n, ...body) => { offsets[n] = size; add(`${n} 0 obj\n`); body.forEach(add); add('\nendobj\n'); };
        const k = Math.min(PAGE[0] / w, PAGE[1] / h); // dài hơn một trang thì thu nhỏ cho vừa
        const iw = w * k, ih = h * k;
        const content = `q ${iw.toFixed(2)} 0 0 ${ih.toFixed(2)} ${((PAGE[0] - iw) / 2).toFixed(2)} ${(PAGE[1] - ih).toFixed(2)} cm /I Do Q`;
        add('%PDF-1.4\n');
        obj(1, '<</Type/Catalog/Pages 2 0 R>>');
        obj(2, '<</Type/Pages/Kids[3 0 R]/Count 1>>');
        obj(3, `<</Type/Page/Parent 2 0 R/MediaBox[0 0 ${PAGE.join(' ')}]/Resources<</XObject<</I 4 0 R>>>>/Contents 5 0 R>>`);
        obj(4, `<</Type/XObject/Subtype/Image/Width ${w}/Height ${h}/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/DCTDecode/Length ${jpeg.length}>>\nstream\n`, jpeg, '\nendstream');
        obj(5, `<</Length ${content.length}>>\nstream\n${content}\nendstream`);
        const xref = size;
        add('xref\n0 6\n0000000000 65535 f \n' + offsets.slice(1).map((o) => String(o).padStart(10, '0') + ' 00000 n \n').join(''));
        add(`trailer\n<</Size 6/Root 1 0 R>>\nstartxref\n${xref}\n%%EOF`);
        return new Blob(parts, { type: 'application/pdf' });
    }

    async function download(report, name) {
        const frame = await frameWith(report);
        try {
            const canvas = draw(frame.contentDocument);
            const image = await new Promise((ok) => canvas.toBlob(ok, 'image/jpeg', 0.92));
            if (!image) throw new Error('trình duyệt không tạo được ảnh');
            const url = URL.createObjectURL(pdf(new Uint8Array(await image.arrayBuffer()), canvas.width, canvas.height));
            const a = Object.assign(document.createElement('a'), { href: url, download: name });
            document.body.append(a);
            a.click();
            a.remove();
            setTimeout(() => URL.revokeObjectURL(url), 60000);
            return url;
        } finally { frame.remove(); }
    }
    return { download };
})();
