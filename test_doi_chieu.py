import os, subprocess, tempfile, math, struct, wave, doi_chieu_giong as D
# 1) đối chiếu
ref = D.tach_van_ban("Con nai đang ăn cỏ, nai nhỏ ngủ ngon.")
assert ref == ['con','nai','đang','ăn','cỏ','nai','nhỏ','ngủ','ngon'], ref
heard = [('con',0.0,.3),('nai',.4,.8),('đang',.9,1.2),('ăn',1.3,1.5),('cổ',1.6,2.0),('nai',2.1,2.5),('nhỏ',2.6,3.0),('ngon',3.5,3.9),('quá',4.0,4.2)]
rows = D.doi_chieu(ref, heard)
tt = [(r['mau'], r['nghe'], r['tt']) for r in rows]
print(tt)
assert ('cỏ','cổ','KHÁC') in tt and ('ngủ','','THIẾU') in tt and ('','quá','THỪA') in tt
assert sum(r['tt']=='KHỚP' for r in rows) == 7
# 2) cắt từ trên âm thanh tổng hợp có 4 đoạn tiếng
d = tempfile.mkdtemp(); p = os.path.join(d,'a.wav')
sr=16000; w=wave.open(p,'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(sr)
for s,e in [(0,.3),(.4,.8),(.9,1.2),(1.3,1.5)]: pass
total=int(sr*5); buf=[0]*total
for s,e in [(0.0,.3),(.4,.8),(2.1,2.5),(2.6,3.0)]:
    for i in range(int(s*sr),int(e*sr)): buf[i]=int(9000*math.sin(i/12))
w.writeframes(struct.pack('<%dh'%total,*buf)); w.close()
da,bo = D.cat_tu(p, rows, os.path.join(d,'tu'))
print(da, bo)
assert 'nai_1.wav' in da and 'nai_2.wav' in da and 'con_1.wav' in da
x = wave.open(os.path.join(d,'tu','nai_1.wav')); dur = x.getnframes()/x.getframerate(); print('nai_1', x.getframerate(), round(dur,2))
assert x.getframerate()==24000 and 0.3 < dur < 0.6
print(D.tom_tat(rows, da, bo)); print('✓ đạt')
