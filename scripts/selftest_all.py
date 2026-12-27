# -*- coding: utf-8 -*-
"""全量门禁自测：逐个跑 scripts 下的 --selftest，任一失败退出1。
用法: python selftest_all.py [--book-dir <书名目录>]
"""
import os, subprocess, sys

SCRIPTS = ['gate_log.py', 'gate_stage1.py', 'gate_stage2.py', 'gate_stage3.py', 'gate_final.py',
           'check_titles.py', 'clean_source.py', 'publish_split.py', 'split_sentences.py',
           'deai_scan.py', 'continuity_ledger.py', 'originality_check.py',
           'style_fingerprint.py', 'review_diff.py', 'run_pipeline.py']

def main():
    here = os.path.dirname(os.path.abspath(__file__))
    failed = []
    for name in SCRIPTS:
        p = subprocess.run([sys.executable, os.path.join(here, name), '--selftest'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        ok = p.returncode == 0
        print('%s %s' % ('PASS' if ok else 'FAIL', name))
        if not ok:
            failed.append(name)
            print(p.stdout[-400:]); print(p.stderr[-400:])
    if '--book-dir' in sys.argv:
        bd = sys.argv[sys.argv.index('--book-dir') + 1]
        from gate_log import log
        log(bd, '开跑前自测', 'selftest_all.py', __file__,
            'PASS' if not failed else 'FAIL', '%d/%d' % (len(SCRIPTS) - len(failed), len(SCRIPTS)))
    print('SELFTEST_ALL %s (%d/%d)' % ('PASS' if not failed else 'FAIL',
                                       len(SCRIPTS) - len(failed), len(SCRIPTS)))
    return 1 if failed else 0

if __name__ == '__main__':
    sys.exit(main())
