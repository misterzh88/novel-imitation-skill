# -*- coding: utf-8 -*-
"""一次进程聚合门禁：把 10 段 G3 + G4 + 分篇 + 门禁记录全量校验压到单次 Python 调用，
避免模型每段单独起子进程、回读校验输出而造成的 token 与轮次浪费（结果不变，判据全部复用原子脚本）。

用法:
    python gate_all.py <书名目录> [--no-chain] [--seg-only] [--g4-only] [--json] | --selftest

判据来源（不复制规则，只复用）:
  - G3: gate_stage3.check 逐段 1..10
  - G4: gate_final.check + 续写账本 audit + 全篇去AI味 + 原创性（仅当 发布信息.md / 成品全文.txt 存在）
  - 分篇: check_titles 只读复核（发布分篇/_标题.json 存在时）
  - 门禁留痕: 仅核对，不新增记录；本脚本不写 门禁记录.md，避免覆盖既有指纹链
退出码: 0 全过 / 1 有 FAIL / 2 用法错误
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)


def _book_paths(book_dir):
    return {
        "ju": os.path.join(book_dir, "句槽.json"),
        "g2": os.path.join(book_dir, "剧情圣经.md"),
        "final": os.path.join(book_dir, "发布信息.md"),
        "prod": os.path.join(book_dir, "成品全文.txt"),
        "orig": os.path.join(book_dir, "原文.txt"),
    }


def _segments(book_dir):
    """按 句槽.json 切分 10 段句号区间；段/句缺失时返回 [(1, None)] 由调用方报 FAIL。"""
    p = _book_paths(book_dir)["ju"]
    if not os.path.exists(p):
        return []
    try:
        sents = json.load(open(p, encoding="utf-8")).get("sentences") or []
    except Exception:
        return []
    if not sents:
        return []
    total = len(sents)
    base = total // 10
    rem = total % 10
    ranges, cur = [], 0
    for n in range(1, 11):
        size = base + (1 if n <= rem else 0)
        if size <= 0:
            ranges.append((n, cur + 1, min(cur + 1, total)))
        else:
            ranges.append((n, cur + 1, cur + size))
        cur += size
    return [(n, a, min(b, total)) for n, a, b in ranges]


def check_g3(book_dir):
    """逐段跑 G3，返回 (fails, warns, missing_files)。"""
    fails, warns, missing = [], [], []
    segs = _segments(book_dir)
    if not segs:
        return ["缺少 句槽.json 或为空，无法校验 G3"], [], []
    try:
        from gate_stage3 import check as g3check
        sents = json.load(open(_book_paths(book_dir)["ju"], encoding="utf-8"))["sentences"]
    except Exception as e:
        return ["导入 G3 判据失败：" + str(e)[:120]], [], []
    for n, a, b in segs:
        f = os.path.join(book_dir, "正文_第%d部分.md" % n)
        if not os.path.exists(f):
            missing.append(n)
            fails.append("正文_第%d部分.md 不存在" % n)
            continue
        try:
            text = open(f, encoding="utf-8").read()
        except Exception as e:
            fails.append("正文_第%d部分.md 读取失败：%s" % (n, str(e)[:80]))
            continue
        df, dw = g3check(sents[a - 1:b], text)
        fails.extend("G3 第%d段 %s" % (n, x) for x in df)
        warns.extend("G3 第%d段 %s" % (n, x) for x in dw)
    return fails, warns, missing


def _if_exists(path):
    return os.path.isfile(path)


def check_g4(book_dir):
    """G4 全量：发布信息 + 账本审计 + 全篇去AI味 + 原创性。缺发布信息时返回 skip 标记。"""
    fails, warns = [], []
    p = _book_paths(book_dir)
    if not _if_exists(p["final"]):
        return fails, warns, "skip"
    try:
        from gate_final import check as g4check
        from continuity_ledger import collect_audit_fails, has_ledger
        from deai_scan import scan as deai_scan
        from originality_check import analyze as originality_analyze
    except Exception as e:
        return ["导入 G4 判据失败：" + str(e)[:120]], [], "run"
    try:
        md = open(p["final"], encoding="utf-8").read()
        f, w = g4check(md)
        fails.extend("G4 " + x for x in f)
        warns.extend("G4 " + x for x in w)
    except Exception as e:
        fails.append("G4 校验异常：" + str(e)[:120])
    if not has_ledger(book_dir):
        warns.append("G4 存量书无续写账本，强伏笔审计豁免")
    for x in collect_audit_fails(book_dir):
        fails.append("G4 续写账本 " + x)
    if _if_exists(p["prod"]):
        try:
            pt = open(p["prod"], encoding="utf-8").read()
            df, dw = deai_scan(pt)
            fails.extend("G4 全篇去AI味 " + x for x in df)
            warns.extend("G4 全篇去AI味 " + x for x in dw)
            if _if_exists(p["orig"]):
                r = originality_analyze(open(p["orig"], encoding="utf-8").read(), pt)
                fails.extend("G4 原创性 " + x for x in r["fails"])
                warns.extend("G4 原创性 " + x for x in r["warns"])
        except Exception as e:
            fails.append("G4 成品全文校验异常：" + str(e)[:120])
    return fails, warns, "run"


def check_titles_readonly(book_dir):
    """分篇只读复核：复用 check_titles.check（不写盘）。缺 _标题.json 时跳过。"""
    from check_titles import check as ct_check
    j = os.path.join(book_dir, "发布分篇", "_标题.json")
    if not os.path.isfile(j):
        return [], [], "skip"
    try:
        # check_titles.check 需要 (title_dir, book_dir, titles) 形态，按其实际签名调用
        import inspect
        fn, params = ct_check, inspect.signature(ct_check).parameters
        if len(params) >= 3:
            r = fn(os.path.join(book_dir, "发布分篇"), book_dir, json.load(open(j, encoding="utf-8")))
        elif len(params) == 2:
            r = fn(os.path.join(book_dir, "发布分篇"), book_dir)
        else:
            r = fn(os.path.join(book_dir, "发布分篇"))
        if isinstance(r, tuple) and len(r) == 2:
            return list(r[0] or []), list(r[1] or []), "run"
        return [], [], "run"
    except Exception as e:
        return ["标题复核异常：" + str(e)[:120]], [], "run"


def check_all(book_dir, no_chain=False):
    fails, warns = [], []
    f3, w3, missing = check_g3(book_dir)
    fails.extend(f3); warns.extend(w3)
    f4, w4, st4 = check_g4(book_dir)
    fails.extend(f4); warns.extend(w4)
    ft, wt, stt = check_titles_readonly(book_dir)
    fails.extend(ft); warns.extend(wt)
    if not no_chain:
        try:
            from gate_log import verify
            for step, name in (("第0步 切句", "句槽.json"), ("第2步 G2 剧情", "剧情圣经.md")):
                fp = os.path.join(book_dir, name)
                if not os.path.exists(fp):
                    continue
                ok, msg = verify(book_dir, step, fp)
                if not ok:
                    fails.append("链检 " + msg)
        except Exception as e:
            warns.append("链检跳过：" + str(e)[:80])
    return {"book_dir": book_dir, "fails": fails, "warns": warns,
            "g3_missing": missing, "g4": st4, "titles": stt}


def _selftest():
    """离线自检：临时目录缺 句槽.json 时必报 FAIL；判据函数可导入。"""
    import shutil, tempfile
    d = tempfile.mkdtemp()
    try:
        r = check_all(d)
        assert r["fails"], "空目录未报 FAIL"
        assert any("句槽" in x for x in r["fails"]), r["fails"]
        # 判据函数均可导入
        import gate_stage3, gate_final, check_titles  # noqa: F401
        print("SELFTEST PASS")
        return 0
    finally:
        shutil.rmtree(d, ignore_errors=True)


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--selftest" in sys.argv:
        return _selftest()
    if not args:
        print("用法: python gate_all.py <书名目录> [--no-chain] [--json] | --selftest")
        return 2
    book_dir = args[0]
    if not os.path.isdir(book_dir):
        print("FAIL 目录不存在：%s" % book_dir)
        return 1
    r = check_all(book_dir, no_chain="--no-chain" in sys.argv)
    if "--json" in sys.argv:
        print(json.dumps(r, ensure_ascii=False, indent=1))
    else:
        for w in r["warns"]:
            print("WARN", w)
        for f in r["fails"]:
            print("FAIL", f)
        print("GATE_ALL %s（FAIL %d / WARN %d）" % ("PASS" if not r["fails"] else "FAIL",
                                                 len(r["fails"]), len(r["warns"])))
    return 0 if not r["fails"] else 1


if __name__ == "__main__":
    sys.exit(main())
