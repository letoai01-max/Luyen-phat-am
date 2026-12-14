#!/usr/bin/env python3
"""
doi_chieu_giong.py  —  Nghe một tệp âm thanh, đối chiếu với văn bản mẫu, (tùy chọn) cắt từng từ.

Dùng:
  python doi_chieu_giong.py cau_truyen.mp3 cau_truyen.txt --ra ket_qua
  python doi_chieu_giong.py cau_truyen.mp3 cau_truyen.txt --ra ket_qua --cat

Cần: pip install faster-whisper ; có ffmpeg trong máy.
Ra:  ket_qua/doi_chieu.csv  (từng từ: mẫu | nghe ra | trạng thái | thời điểm)
     ket_qua/tom_tat.txt
     ket_qua/tu/*.wav       (chỉ khi có --cat; chỉ cắt các từ KHỚP)

Lưu ý: nhận dạng giọng nói có thể sửa lỗi theo ngữ cảnh hoặc nghe nhầm; kết quả chỉ là gợi ý.
Phải nghe lại các tệp đã cắt trước khi dùng làm âm mẫu.
"""
import argparse, csv, difflib, os, re, subprocess, sys, unicodedata

# ---------- chuẩn hóa chữ ----------
def norm(w):
    w = unicodedata.normalize('NFC', w).lower()
    return re.sub(r'[^\w]+', '', w, flags=re.UNICODE)

def tach_van_ban(text):
    return [t for t in (norm(x) for x in text.split()) if t]

# ---------- nhận dạng (chỉ phần này cần mô hình) ----------
def nhan_dang(audio, model_name='small'):
    from faster_whisper import WhisperModel
    m = WhisperModel(model_name, device='cpu', compute_type='int8')
    segs, _ = m.transcribe(audio, language='vi', word_timestamps=True, vad_filter=False,
                           beam_size=5, condition_on_previous_text=False)
    out = []
    for s in segs:
        for w in (s.words or []):
            t = norm(w.word)
            if t: out.append((t, float(w.start), float(w.end)))
    return out

# ---------- đối chiếu ----------
def doi_chieu(ref, heard):
    """ref: list[str]; heard: list[(word,start,end)] -> list[dict]"""
    hw = [h[0] for h in heard]
    sm = difflib.SequenceMatcher(a=ref, b=hw, autojunk=False)
    rows = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == 'equal':
            for k in range(i2 - i1):
                _, s, e = heard[j1 + k]
                rows.append(dict(mau=ref[i1 + k], nghe=hw[j1 + k], tt='KHỚP', bat_dau=s, ket_thuc=e))
        elif tag == 'replace':
            n = max(i2 - i1, j2 - j1)
            for k in range(n):
                r = ref[i1 + k] if i1 + k < i2 else ''
                h = heard[j1 + k] if j1 + k < j2 else None
                tt = 'KHÁC' if r and h else ('THỪA' if h else 'THIẾU')
                rows.append(dict(mau=r, nghe=h[0] if h else '', tt=tt,
                                 bat_dau=h[1] if h else '', ket_thuc=h[2] if h else ''))
        elif tag == 'delete':
            for k in range(i1, i2):
                rows.append(dict(mau=ref[k], nghe='', tt='THIẾU', bat_dau='', ket_thuc=''))
        elif tag == 'insert':
            for k in range(j1, j2):
                rows.append(dict(mau='', nghe=hw[k], tt='THỪA', bat_dau=heard[k][1], ket_thuc=heard[k][2]))
    return rows

# ---------- cắt từ ----------
MIN_S, MAX_S, PAD = 0.15, 2.0, 0.06

def cat_tu(audio, rows, thu_muc, rate=24000):
    os.makedirs(thu_muc, exist_ok=True)
    dem, da, bo = {}, [], []
    # ranh giới: không cắt lẹm sang từ bên cạnh
    for i, r in enumerate(rows):
        if r['tt'] != 'KHỚP': continue
        s, e = float(r['bat_dau']), float(r['ket_thuc'])
        prev_e = max([float(x['ket_thuc']) for x in rows[:i] if x['ket_thuc'] != ''] or [0.0])
        nxt = [float(x['bat_dau']) for x in rows[i + 1:] if x['bat_dau'] != '']
        s2 = max(s - PAD, (prev_e + s) / 2 if prev_e < s else s)
        e2 = e + PAD if not nxt else min(e + PAD, (e + nxt[0]) / 2 if nxt[0] > e else e)
        d = e2 - s2
        if d < MIN_S or d > MAX_S:
            bo.append((r['mau'], round(d, 2))); continue
        dem[r['mau']] = dem.get(r['mau'], 0) + 1
        ten = f"{r['mau']}_{dem[r['mau']]}.wav"
        subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-ss', f'{s2:.3f}', '-t', f'{d:.3f}', '-i', audio,
                        '-ac', '1', '-ar', str(rate), '-af', 'loudnorm=I=-20:TP=-2:LRA=7,afade=t=in:d=0.01,afade=t=out:st=%.3f:d=0.03' % max(d - 0.03, 0),
                        os.path.join(thu_muc, ten)], check=True)
        da.append(ten)
    return da, bo

def tom_tat(rows, da, bo):
    n = len(rows)
    c = {k: sum(1 for r in rows if r['tt'] == k) for k in ('KHỚP', 'KHÁC', 'THIẾU', 'THỪA')}
    ref_n = c['KHỚP'] + c['KHÁC'] + c['THIẾU']
    s = [f"Số từ trong văn bản mẫu: {ref_n}",
         f"Khớp: {c['KHỚP']}   Khác: {c['KHÁC']}   Thiếu: {c['THIẾU']}   Thừa: {c['THỪA']}",
         f"Tỉ lệ khớp: {c['KHỚP'] / ref_n * 100:.0f}%" if ref_n else "Văn bản mẫu rỗng"]
    if da is not None:
        s.append(f"Đã cắt {len(da)} từ; bỏ {len(bo)} từ vì quá ngắn hoặc quá dài: " + ', '.join(f'{w} ({d}s)' for w, d in bo))
    s.append("Các chỗ KHÁC/THIẾU cần nghe lại: máy có thể nghe nhầm, không chắc là người đọc sai.")
    return '\n'.join(s)

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('audio'); ap.add_argument('van_ban')
    ap.add_argument('--ra', default='ket_qua'); ap.add_argument('--model', default='small')
    ap.add_argument('--cat', action='store_true', help='cắt các từ KHỚP thành tệp WAV riêng')
    a = ap.parse_args()
    ref = tach_van_ban(open(a.van_ban, encoding='utf-8').read())
    os.makedirs(a.ra, exist_ok=True)
    heard = nhan_dang(a.audio, a.model)
    rows = doi_chieu(ref, heard)
    with open(os.path.join(a.ra, 'doi_chieu.csv'), 'w', newline='', encoding='utf-8-sig') as f:
        w = csv.DictWriter(f, ['mau', 'nghe', 'tt', 'bat_dau', 'ket_thuc']); w.writeheader(); w.writerows(rows)
    da = bo = None
    if a.cat: da, bo = cat_tu(a.audio, rows, os.path.join(a.ra, 'tu'))
    t = tom_tat(rows, da, bo); open(os.path.join(a.ra, 'tom_tat.txt'), 'w', encoding='utf-8').write(t); print(t)

if __name__ == '__main__':
    main()
