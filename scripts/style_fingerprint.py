# -*- coding: utf-8 -*-
"""文风指纹：从原文提取9轴分布，仿写成品的偏差。
用法: python style_fingerprint.py <原文.txt> [--compare 成品.txt] [--json out] | --selftest
"""
import json, re, sys, statistics

def _sents(t):
    t = re.sub(r'\s+', '', t or '')
    return [s for s in re.split(r'(?<=[。！？])', t) if s]

def fingerprint(text):
    t = re.sub(r'\s+', '', text or '')
    s = _sents(t); n = max(len(s), 1)
    lens = [len(x) for x in s]
    joined = ''.join(s)
    return {
        'sent_n': len(s),
        'len_mean': round(statistics.mean(lens), 1) if lens else 0,
        'len_sd': round(statistics.pstdev(lens), 1) if len(lens) > 1 else 0,
        'dialogue_ratio': round(sum(1 for x in s if any(q in x for q in '“「『」』”')) / n, 3),
        'punct_density': round(sum(t.count(c) for c in '，、；：…—') / n, 2),
        'exclaim_ratio': round(sum(1 for x in s if '！' in x or '?' in x or '？' in x) / n, 3),
        'question_ratio': round(sum(1 for x in s if '？' in x or '?' in x) / n, 3),
        'avg_clause': round(sum(sum(x.count(c) for c in '，、；：…—') for x in s) / n, 2),
        'func_words': round(sum(joined.count(w) for w in ('的','了','着','过','地','得','是','在')) / max(len(joined), 1), 3),
    }

def compare(orig, prod):
    a, b = fingerprint(orig), fingerprint(prod)
    diffs = {}
    for k in ('len_mean','len_sd','dialogue_ratio','punct_density','exclaim_ratio','question_ratio','func_words'):
        av, bv = a.get(k, 0), b.get(k, 0)
        base = av if av else 1
        diffs[k] = round(abs(bv - av) / base, 2)
    return {'original':a, 'product':b, 'diffs':diffs, 'max_dev': max(diffs.values()) if diffs else 0}

def main():
    if '--selftest' in sys.argv:
        t = '他推开门。屋里没人。桌上放着半碗饭。她忽然说：“我走了。”\n他追出门。巷子很黑。'
        fp = fingerprint(t)
        assert fp['sent_n'] >= 3 and fp['len_mean'] > 0, fp
        cmp = compare(t, t + '\n她回头看了一眼。')
        assert cmp['max_dev'] < 0.5, cmp['max_dev']
        print('SELFTEST PASS'); return 0
    if len(sys.argv) < 2:
        print('用法: python style_fingerprint.py <原文> [--json out] | --selftest'); return 2
    orig = open(sys.argv[1], encoding='utf-8').read()
    out = fingerprint(orig)
    if '--compare' in sys.argv:
        prod = open(sys.argv[sys.argv.index('--compare')+1], encoding='utf-8').read()
        out = compare(orig, prod)
    if '--json' in sys.argv:
        json.dump(out, open(sys.argv[sys.argv.index('--json')+1],'w',encoding='utf-8'), ensure_ascii=False, indent=1)
    print(json.dumps(out, ensure_ascii=False, indent=1))
    if isinstance(out, dict) and out.get('max_dev', 0) > 0.6:
        print('WARN 文风偏差max_dev=%.2f 偏高，人工复核' % out['max_dev']); return 1
    return 0

if __name__ == '__main__':
    sys.exit(main())
