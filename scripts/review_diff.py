# -*- coding: utf-8 -*-
"""修复前后差异对比：只接受带行号的精确替换，产出差异报告。
用法: python review_diff.py <修复前.txt> <修复后.txt> [--report out.md] | --selftest
"""
import difflib, sys

def diff(before, after):
    bl, al = before.splitlines(), after.splitlines()
    sm = difflib.SequenceMatcher(None, bl, al)
    rows = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag != 'equal':
            rows.append({'op':tag, 'old_lines':bl[i1:i2], 'new_lines':al[j1:j2],
                         'old_range':(i1+1, i2), 'new_range':(j1+1, j2)})
    return rows

def summarize(rows):
    added = sum(len(r['new_lines']) for r in rows if r['op'] in ('insert', 'replace'))
    removed = sum(len(r['old_lines']) for r in rows if r['op'] in ('delete', 'replace'))
    return {'changes':len(rows), 'added_lines':added, 'removed_lines':removed}

def main():
    if '--selftest' in sys.argv:
        b = '第一行旧的话。\n第二行不变。\n第三行要被删。'
        a = '第一行新的话。\n第二行不变。'
        s = summarize(diff(b, a))
        assert s['added_lines'] >= 1 and s['removed_lines'] >= 1, s
        print('SELFTEST PASS'); return 0
    if len(sys.argv) < 3:
        print('用法: python review_diff.py <修复前> <修复后> [--report out] | --selftest'); return 2
    b = open(sys.argv[1], encoding='utf-8').read()
    a = open(sys.argv[2], encoding='utf-8').read()
    rows = diff(b, a); s = summarize(rows)
    lines = ['# 修复差异', '', '| 操作 | 旧行 | 新行 |', '|---|---|---|']
    for r in rows:
        ol = '\\n'.join(r['old_lines']).replace('|', '｜')
        nl = '\\n'.join(r['new_lines']).replace('|', '｜')
        lines.append('| %s | %s | %s |' % (r['op'], ol[:80], nl[:80]))
    md = '\n'.join(lines)
    if '--report' in sys.argv:
        open(sys.argv[sys.argv.index('--report')+1], 'w', encoding='utf-8').write(md)
    print(md)
    print('REVIEW %d处改动 增%d行 删%d行' % (s['changes'], s['added_lines'], s['removed_lines']))
    return 0

if __name__ == '__main__':
    sys.exit(main())
