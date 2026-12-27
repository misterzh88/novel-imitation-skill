# -*- coding: utf-8 -*-
"""流水线断点续跑：记录每本书当前步与段。
用法: python run_pipeline.py <book_dir> set <step> [--seg N]
      python run_pipeline.py <book_dir> get
      python run_pipeline.py <book_dir> resume | --selftest
"""
import json, os, sys
FNAME = '流水线状态.json'
STEPS = ['第-1步 抓取','第0步 切句','第1步 G1','第2步 G2','第3步 G3','第4步 G4','第5步 成品','第6步 分篇']

def _p(book_dir):
    return os.path.join(book_dir, FNAME)

def get(book_dir):
    p = _p(book_dir)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {'step':'', 'seg':0, 'history':[]}

def set_state(book_dir, step, seg=None, verdict='', reason=''):
    d = get(book_dir); d['step'] = step
    d['verdict'] = verdict; d['reason'] = reason
    if seg is not None: d['seg'] = int(seg)
    d.setdefault('history', []).append({'step':step, 'seg':d['seg'],
                                        'verdict':verdict, 'reason':reason})
    json.dump(d, open(_p(book_dir),'w',encoding='utf-8'), ensure_ascii=False, indent=1)
    return d

def resume(book_dir):
    d = get(book_dir)
    if not d.get('step'):
        return '从第0步开始（无历史）'
    i = STEPS.index(d['step']) if d['step'] in STEPS else -1
    nxt = STEPS[i+1] if 0 <= i < len(STEPS)-1 else '已完成'
    return '上次 %s（段%s），下一步 %s' % (d['step'], d.get('seg'), nxt)

def main():
    if '--selftest' in sys.argv:
        import tempfile, shutil
        d = tempfile.mkdtemp()
        try:
            set_state(d, '第1步 G1'); set_state(d, '第3步 G3', 2)
            assert get(d)['seg'] == 2
            assert '下一步 第4步' in resume(d), resume(d)
            print('SELFTEST PASS'); return 0
        finally:
            shutil.rmtree(d, ignore_errors=True)
    if len(sys.argv) < 3:
        print('用法: run_pipeline.py <book> set/get/resume | --selftest'); return 2
    book, cmd = sys.argv[1], sys.argv[2]
    if cmd == 'get': print(json.dumps(get(book), ensure_ascii=False, indent=1)); return 0
    if cmd == 'set':
        seg = int(sys.argv[sys.argv.index('--seg')+1]) if '--seg' in sys.argv else None
        verdict = sys.argv[sys.argv.index('--verdict')+1] if '--verdict' in sys.argv else ''
        reason = sys.argv[sys.argv.index('--reason')+1] if '--reason' in sys.argv else ''
        print(json.dumps(set_state(book, sys.argv[3], seg, verdict, reason), ensure_ascii=False, indent=1)); return 0
    if cmd == 'resume': print(resume(book)); return 0
    return 2

if __name__ == '__main__':
    sys.exit(main())
