# -*- coding: utf-8 -*-
"""续写账本：每段提交人物/伏笔状态，审计前后矛盾。
用法: python continuity_ledger.py init <book_dir> [--char 甲,乙]
      python continuity_ledger.py check <book_dir> <段号>
      python continuity_ledger.py commit <book_dir> <段号> <变更.json>
      python continuity_ledger.py audit <book_dir> | --selftest
"""
import json, os, sys

FNAME = '续写账本.json'

def _p(book_dir):
    return os.path.join(book_dir, FNAME)

def has_ledger(book_dir):
    return os.path.exists(_p(book_dir))

def _load(book_dir):
    p = _p(book_dir)
    return json.load(open(p, encoding='utf-8')) if os.path.exists(p) else {'segments':{}, 'chars':{}, 'foreshadows':[]}

def _save(book_dir, d):
    json.dump(d, open(_p(book_dir),'w',encoding='utf-8'), ensure_ascii=False, indent=1)

def init(book_dir, chars=None):
    d = _load(book_dir)
    for c in (chars or []):
        d['chars'].setdefault(c, {'alive':True, 'loc':'未知', 'state':''})
    _save(book_dir, d); return 0

def commit(book_dir, seg, changes):
    d = _load(book_dir); seg = str(seg)
    d['segments'][seg] = changes
    for c, info in changes.get('chars', {}).items():
        d['chars'][c] = info
    for f in changes.get('foreshadows', []):
        d['foreshadows'].append(f)
    _save(book_dir, d); return 0

def check(book_dir, seg, quiet=False):
    d = _load(book_dir); seg = int(seg)
    prev = [int(k) for k in d['segments'] if int(k) < seg]
    if seg > 1 and (seg - 1) not in prev:
        if not quiet:
            print('FAIL 第%d段缺前一段(%d)提交' % (seg, seg-1))
        return 1
    if not quiet:
        print('PASS 第%d段可续写（已有%d段账本）' % (seg, len(prev)))
    return 0

def collect_audit_fails(book_dir):
    d = _load(book_dir); fails = []
    resolved = {f.get('name') for f in d.get('foreshadows', []) if f.get('resolved')}
    for f in d.get('foreshadows', []):
        if f.get('must') and f.get('name') not in resolved:
            fails.append('强伏笔未回收：%s（第%s段埋）' % (f.get('name'), f.get('at')))
    for c, info in d.get('chars', {}).items():
        if info.get('alive') is False and info.get('revived'):
            fails.append('人物死后复活未交代：%s' % c)
    return fails

def audit(book_dir, quiet=False):
    fails = collect_audit_fails(book_dir)
    if not quiet:
        for x in fails: print('FAIL', x)
        print('AUDIT %s' % ('FAIL' if fails else 'PASS'))
    return 1 if fails else 0

def main():
    if '--selftest' in sys.argv:
        import tempfile, shutil
        d = tempfile.mkdtemp()
        try:
            init(d, ['甲','乙'])
            commit(d, 1, {'chars':{'甲':{'alive':True,'loc':'屋'}},
                          'foreshadows':[{'name':'玉佩','must':True,'at':1,'resolved':False}]})
            assert check(d, 2) == 0
            assert audit(d) == 1, '强伏笔未回收未报错'
            commit(d, 2, {'foreshadows':[{'name':'玉佩','must':True,'at':1,'resolved':True}]})
            assert audit(d) == 0, '回收后仍报错'
            print('SELFTEST PASS'); return 0
        finally:
            shutil.rmtree(d, ignore_errors=True)
    if len(sys.argv) < 2:
        print('用法: init/check/commit/audit | --selftest'); return 2
    cmd = sys.argv[1]
    if cmd == 'init':
        chars = sys.argv[sys.argv.index('--char')+1].split(',') if '--char' in sys.argv else None
        return init(sys.argv[2], chars)
    if cmd == 'check': return check(sys.argv[2], sys.argv[3])
    if cmd == 'commit': return commit(sys.argv[2], sys.argv[3], json.load(open(sys.argv[4], encoding='utf-8')))
    if cmd == 'audit': return audit(sys.argv[2])
    return 2

if __name__ == '__main__':
    sys.exit(main())
