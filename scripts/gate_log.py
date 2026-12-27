# -*- coding: utf-8 -*-
"""门禁留痕：把每次门禁的结论与被检文件指纹追加到 <书名>/门禁记录.md，
并校验上游记录存在、且指纹与当前文件一致。

留痕只证明两件机器能判的事：
  1. 这道闸跑过（有没有跳步）
  2. 过闸之后文件有没有被改过（指纹是否对得上）
它不证明内容质量。PASS 只说明「这道闸没拦住」，不说明「产物好」。

用法（脚本内部调用，一般不直接跑）:
    python gate_log.py --backfill <书名目录>     存量产物补记，备注标「存量补记」
    python gate_log.py --selftest
"""
import hashlib, os, sys, time, glob

FNAME = '门禁记录.md'
HEAD = ('# 门禁记录\n\n'
        '每行一条，竖线分隔，格式：时间 | 步骤 | 脚本 | 目标文件 | 结论 | 指纹 | 备注\n'
        '指纹为文件内容 SHA1 前 10 位。记录与文件不符，说明过闸后文件被改过。\n\n')
CHAIN_HINT = '（重跑存量产物时可用 --no-chain 关闭链检）'

S0 = '第0步 切句'
S1 = '第1步 G1 拆解'
S2 = '第2步 G2 剧情'
S3 = '第3步 G3 正文'
S4 = '第4步 G4 发布信息'
S5 = '第5步 成品全文'
S6 = '第6步 发布分篇'


def fp(path):
    """文件内容指纹，取 SHA1 前 10 位；文件不存在返回空串。"""
    if not path or not os.path.exists(path):
        return ''
    return hashlib.sha1(open(path, 'rb').read()).hexdigest()[:10]


def _path(book_dir):
    return os.path.join(book_dir, FNAME)


def log(book_dir, step, script, target, verdict, note=''):
    """追加一条记录。target 只存文件名，记录可随目录整体搬迁。"""
    p = _path(book_dir)
    new = not os.path.exists(p)
    with open(p, 'a', encoding='utf-8') as f:
        if new:
            f.write(HEAD)
        f.write('%s | %s | %s | %s | %s | %s | %s\n' % (
            time.strftime('%Y-%m-%d %H:%M'), step, script,
            os.path.basename(target), verdict, fp(target), note or '-'))


def records(book_dir):
    p = _path(book_dir)
    if not os.path.exists(p):
        return []
    out = []
    for ln in open(p, encoding='utf-8').read().splitlines():
        if not ln.strip() or ln.startswith('#') or ln.startswith('每行') or ln.startswith('指纹'):
            continue
        c = [x.strip() for x in ln.split('|')]
        if len(c) < 6:
            continue
        out.append({'time': c[0], 'step': c[1], 'script': c[2],
                    'target': c[3], 'verdict': c[4], 'fp': c[5],
                    'note': c[6] if len(c) > 6 else ''})
    return out


def last_pass(book_dir, step, target=None):
    """取该步骤最后一条 PASS 记录；给了 target 只认该文件的记录。"""
    t = os.path.basename(target) if target else None
    hit = [r for r in records(book_dir)
           if r['step'] == step and r['verdict'].startswith('PASS')
           and (t is None or r['target'] == t)]
    return hit[-1] if hit else None


def has_any(book_dir, step):
    return any(r['step'] == step and r['verdict'].startswith('PASS')
               for r in records(book_dir))


def verify(book_dir, step, target):
    """校验上游记录。返回 (ok, 说明)。"""
    base = os.path.basename(target)
    r = last_pass(book_dir, step, target)
    if not r:
        return False, ('缺「%s」门禁记录：未见 %s 的 PASS 记录，须先跑该步%s'
                       % (step, base, CHAIN_HINT))
    cur = fp(target)
    if not cur:
        return False, ('「%s」的被检文件 %s 已不存在，无法核对，须重跑该步'
                       % (step, base))
    if r['fp'] != cur:
        return False, ('「%s」记录与当前 %s 不符（记录 %s，实际 %s），'
                       '该文件过闸后被改过，须重跑「%s」%s'
                       % (step, base, r['fp'], cur, step, CHAIN_HINT))
    return True, ''


BACKFILL = [(S0, '句槽.json'), (S1, '拆解档案.md'), (S2, '剧情圣经.md'),
            (S4, '发布信息.md'), (S5, '成品全文.txt'),
            (S6, os.path.join('发布分篇', '_标题.json'))]


def backfill(book_dir):
    """存量产物补记。只对已存在的文件写指纹，备注如实标「存量补记」，
    不冒充当时跑过的证据。已有 PASS 记录的文件跳过。"""
    n = 0
    jobs = [(s, os.path.join(book_dir, f)) for s, f in BACKFILL]
    for p in sorted(glob.glob(os.path.join(book_dir, '正文_第*部分.md'))):
        jobs.append((S3, p))
    for step, target in jobs:
        if not os.path.exists(target):
            continue
        if last_pass(book_dir, step, target):
            continue
        log(book_dir, step, 'backfill', target, 'PASS', '存量补记（未重新执行）')
        n += 1
    return n


def _selftest():
    import shutil, tempfile
    d = tempfile.mkdtemp()
    try:
        f = os.path.join(d, 'a.md')
        open(f, 'w', encoding='utf-8').write('v1')
        # 1 无记录须判缺
        ok, msg = verify(d, S1, f)
        assert not ok and '缺' in msg, msg
        # 2 记录后可过
        log(d, S0, 'x.py', f, 'PASS', 't')
        ok, msg = verify(d, S0, f)
        assert ok, msg
        # 3 文件改动后指纹不符须判失效
        open(f, 'w', encoding='utf-8').write('v2-changed')
        ok, msg = verify(d, S0, f)
        assert not ok and '不符' in msg, msg
        # 4 WARN 结论也算 PASS 记录
        log(d, S2, 'x.py', f, 'PASS(2WARN)', 't')
        ok, _ = verify(d, S2, f)
        assert ok
        # 5 FAIL 记录不顶 PASS 用
        g = os.path.join(d, 'b.md')
        open(g, 'w', encoding='utf-8').write('x')
        log(d, S4, 'x.py', g, 'FAIL', '-')
        ok, msg = verify(d, S4, g)
        assert not ok and '缺' in msg, msg
        # 6 按文件名归档，目标改名后查不到旧记录
        h = os.path.join(d, 'c.md')
        open(h, 'w', encoding='utf-8').write('x')
        log(d, S5, 'x.py', h, 'PASS', '-')
        os.rename(h, os.path.join(d, 'c2.md'))
        ok, msg = verify(d, S5, os.path.join(d, 'c2.md'))
        assert not ok, msg
        print('SELFTEST PASS')
        return 0
    finally:
        shutil.rmtree(d, ignore_errors=True)


if __name__ == '__main__':
    if '--selftest' in sys.argv:
        sys.exit(_selftest())
    if '--backfill' in sys.argv:
        bd = sys.argv[sys.argv.index('--backfill') + 1]
        n = backfill(bd)
        print('补记 %d 条 -> %s' % (n, _path(bd)))
        sys.exit(0)
    print(__doc__)
