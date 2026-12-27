# -*- coding: utf-8 -*-
"""G4 发布信息门禁（标签/作品名/人设/金句/简介硬闸）。

「## 标题」字段存的是全书作品名，不超 15 字。它与第6步每篇一条的钩子句
（16-20 字）是两个层级，别把钩子句写进这个字段。

用法: python gate_final.py <发布信息.md> [--no-chain] | --selftest
--no-chain 跳过上游 G3 记录校验（只用于存量产物）。PASS 后自动追加门禁记录。
FAIL 退出码1。字数口径：去空白逐字计。
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gate_log import log, verify
from deai_scan import scan as deai_scan
from continuity_ledger import collect_audit_fails, has_ledger
from originality_check import analyze as originality_analyze

SECTIONS = ["标签", "标题", "主角名称", "主角人设", "一句话金句", "作品简介"]

def count_cn(s):
    return len(re.sub(r"\s+", "", s or ""))

def _parse(md):
    ms = list(re.finditer(r"^##\s*(.+)$", md, re.M))
    out = {}
    for k, m in enumerate(ms):
        end = ms[k + 1].start() if k + 1 < len(ms) else len(md)
        out[m.group(1).strip()] = md[m.end():end].strip()
    return out

def check(md):
    fails, warns = [], []
    sec = _parse(md)
    for s in SECTIONS:
        if s not in sec:
            fails.append("缺少「## %s」节" % s)
    if fails:
        return fails, warns
    lines = [re.sub(r"^\d+[.、]\s*", "", l).strip()
             for l in sec["标签"].splitlines() if l.strip()]
    if len(lines) == 1:
        lines = [t.strip() for t in re.split(r"[、，,]", lines[0]) if t.strip()]
    if len(lines) != 10:
        fails.append("标签须为10个，当前%d个" % len(lines))
    title = count_cn(sec["标题"].splitlines()[0] if sec["标题"] else "")
    if title > 15:
        fails.append("作品名%d字，超15字死线" % title)
    elif title < 6:
        warns.append("作品名仅%d字，信息量偏少" % title)
    if not sec["主角名称"].strip():
        fails.append("主角名称为空")
    ps = count_cn(sec["主角人设"])
    if ps > 25:
        fails.append("主角人设%d字，超25字" % ps)
    elif "VS" not in sec["主角人设"].upper():
        warns.append("主角人设建议用「VS」连接双方人设")
    jj = count_cn(sec["一句话金句"])
    if jj > 25:
        fails.append("一句话金句%d字，超25字" % jj)
    intro = count_cn(sec["作品简介"])
    if not 450 <= intro <= 550:
        fails.append("作品简介%d字，须450-550字" % intro)
    return fails, warns

def main():
    if "--selftest" in sys.argv:
        tags = "\n".join("%d. 标签%d" % (i, i) for i in range(1, 11))
        intro = "他在绝境中完成了反击。" * 45
        good = ("# 发布信息\n## 标题\n出差七天她才知道谁最爱她\n## 标签\n%s\n"
                "## 主角名称\n林晚-周叙\n## 主角人设\n落魄千金VS冷面继承者\n"
                "## 一句话金句\n一场豪门联姻卷出十年旧案\n## 作品简介\n%s\n" % (tags, intro))
        f1, _ = check(good)
        assert not f1, f1
        f2, _ = check(good.replace("出差七天她才知道谁最爱她", "出差七天她才知道谁最爱她而且秘密远比想象中更可怕"))
        assert f2, "故障注入未报错"
        # 层级别混淆：把第6步的 16-20 字钩子句误写进 `## 标题` 必须被拦
        f3, _ = check(good.replace("出差七天她才知道谁最爱她", "出差七天她才知道谁最爱她可见这家人个个藏着旧账"))
        assert f3, "16 字以上的钩子句写进作品名字段未报错"
        assert any("15字" in x for x in f3), f3
        print("SELFTEST PASS"); return 0
    if len(sys.argv) < 2:
        print("用法: python gate_final.py <发布信息.md> [--no-chain] | --selftest"); return 2
    path = sys.argv[1]
    book_dir = os.path.dirname(os.path.abspath(path))
    fails, warns = check(open(path, encoding="utf-8").read())
    chain = []
    if "--no-chain" not in sys.argv:
        miss = []
        for n in range(1, 11):
            f = os.path.join(book_dir, "正文_第%d部分.md" % n)
            if not os.path.exists(f):
                miss.append("正文_第%d部分.md 不存在" % n); continue
            ok, _ = verify(book_dir, "第3步 G3 正文", f)
            if not ok:
                miss.append("正文_第%d部分.md 无有效 G3 记录" % n)
        if miss:
            chain.append("上游 G3 缺记录：%s（先跑 gate_stage3.py，或加 --no-chain 只跑本步）"
                         % "、".join(miss[:5]) + ("等%d项" % len(miss) if len(miss) > 5 else ""))
        if not has_ledger(book_dir):
            warns.append("存量书无续写账本，强伏笔审计豁免")
        for x in collect_audit_fails(book_dir):
            fails.append("续写账本 " + x)
        prod = os.path.join(book_dir, "成品全文.txt")
        if os.path.exists(prod):
            prod_text = open(prod, encoding="utf-8").read()
            df, dw = deai_scan(prod_text)
            fails.extend("全篇去AI味 " + x for x in df)
            warns.extend("全篇去AI味 " + x for x in dw)
            orig = os.path.join(book_dir, "原文.txt")
            if os.path.exists(orig):
                r = originality_analyze(open(orig, encoding="utf-8").read(), prod_text)
                fails.extend("原创性 " + x for x in r["fails"])
                warns.extend("原创性 " + x for x in r["warns"])
    for w in warns: print("WARN", w)
    for f in fails + chain: print("FAIL", f)
    if fails or chain:
        print("G4 FAIL 共%d项" % (len(fails) + len(chain))); return 1
    log(book_dir, "第4步 G4 发布信息", "gate_final.py", path,
        "PASS(%dWARN)" % len(warns) if warns else "PASS")
    print("G4 PASS%s" % ("（%d条WARN）" % len(warns) if warns else "")); return 0

if __name__ == "__main__":
    sys.exit(main())
