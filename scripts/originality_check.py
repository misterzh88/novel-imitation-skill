# -*- coding: utf-8 -*-
"""原创性体检：原文 vs 成品，查字面复制。
用法: python originality_check.py <原文.txt> <成品全文.txt> [--json out] | --selftest
阈值: 8字片段重合率<=12%, 最长公共子串<=25字。"""
import difflib, json, re, sys
TH_OVERLAP = 12.0
TH_LCS = 25

def _norm(t):
    return re.sub(r'\s+', '', t or '')

def _grams(t, n=8):
    return {t[i:i+n] for i in range(len(t)-n+1)} if len(t) >= n else set()

def longest_common(a, b):
    if not a or not b: return 0, ''
    sm = difflib.SequenceMatcher(None, a, b, autojunk=False)
    m = sm.find_longest_match(0, len(a), 0, len(b))
    return m.size, a[m.a:m.a+m.size]

def analyze(orig, prod):
    o, p = _norm(orig), _norm(prod)
    og, pg = _grams(o), _grams(p)
    if pg:
        ov = len(og & pg) / len(pg) * 100
        det = sorted(og & pg)[:20]
    else:
        ov, det = 0, []
    lcs, sub = longest_common(o, p)
    fails, warns = [], []
    if ov > TH_OVERLAP:
        fails.append('8字片段重合%.1f%% > %s%%' % (ov, TH_OVERLAP))
    if lcs > TH_LCS:
        fails.append('最长公共子串%d字 > %d字: %s' % (lcs, TH_LCS, sub[:40]))
    return {'overlap_pct':round(ov,1), 'lcs':lcs, 'lcs_text':sub,
            'shared_frags':det, 'fails':fails, 'warns':warns}

def main():
    if '--selftest' in sys.argv:
        o = '她站在门口，手里攥着那封信，迟迟没有推门进去。'
        p = '她立在门边，手中握着那页纸，半天没敢推开门。'
        r = analyze(o, p)
        assert not r['fails'], r['fails']
        r2 = analyze(o, o)
        assert r2['fails'], '照抄未报'
        print('SELFTEST PASS'); return 0
    if len(sys.argv) < 3:
        print('用法: python originality_check.py <原文> <成品> [--json out] | --selftest'); return 2
    o = open(sys.argv[1], encoding='utf-8').read()
    p = open(sys.argv[2], encoding='utf-8').read()
    r = analyze(o, p)
    if '--json' in sys.argv:
        r['orig'], r['prod'] = sys.argv[1], sys.argv[2]
        json.dump(r, open(sys.argv[sys.argv.index('--json')+1],'w',encoding='utf-8'), ensure_ascii=False, indent=1)
    for x in r['fails']: print('FAIL', x)
    for x in r['warns']: print('WARN', x)
    print('ORIGINALITY %s 重合%.1f%% LCS%d字' % ('FAIL' if r['fails'] else 'PASS', r['overlap_pct'], r['lcs']))
    return 1 if r['fails'] else 0

if __name__ == '__main__':
    sys.exit(main())
