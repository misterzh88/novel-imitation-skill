# -*- coding: utf-8 -*-
"""G1 阶段1拆解档案门禁。
用法: python gate_stage1.py <拆解档案.md> [--no-chain] | --selftest
--no-chain 跳过上游第0步记录校验（只用于存量产物）。
PASS 后自动追加门禁记录。FAIL 退出码1，WARN 不判废。
"""
import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gate_log import log, verify

CHAR_FIELDS = ["原身份", "核心底色", "可替换外壳", "核心经历与创伤", "核心欲望", "人物关系", "剧情功能"]
PART_FIELDS = ["主要剧情", "核心爽点", "核心情绪", "人物关系推进", "剧情作用", "必须保留的底层功能", "可替换外壳"]
EMOTIONS = ["屈辱", "心疼", "心动", "自卑", "反击", "被接纳", "身份揭露", "救赎", "牺牲", "愤怒", "恐惧",
            "羞耻", "不安", "紧张", "绝望", "希望", "温暖", "甜蜜", "嫉妒", "不甘", "释然", "愧疚",
            "依赖", "信任", "怀疑", "震惊", "委屈", "孤独", "感动", "期待", "痛快", "悔恨", "怜惜",
            "平静", "无力", "坚定", "心酸", "骄傲", "震惊", "失望", "暖意", "刺痛", "落差"]

def _sections(md, pat):
    ms = list(re.finditer(pat, md, re.M))
    out = []
    for k, m in enumerate(ms):
        end = ms[k + 1].start() if k + 1 < len(ms) else len(md)
        out.append((m.group(), md[m.start():end]))
    return out

def check(md):
    fails, warns = [], []
    if not re.search(r"^##\s*人物拆解", md, re.M):
        fails.append("缺少「## 人物拆解」节")
    chars = _sections(md, r"^###\s*人物\d+.*$")
    if len(chars) < 2:
        fails.append("人物拆解不足2人，当前%d人（格式：### 人物1：名字）" % len(chars))
    for h, sec in chars:
        name = h.split("：")[-1].strip() if "：" in h else h.strip()
        for f in CHAR_FIELDS:
            if not re.search(r"^\s*[-*]\s*%s\s*[:：]" % re.escape(f), sec, re.M):
                fails.append("人物[%s]缺字段「%s」" % (name, f))
    parts = _sections(md, r"^###\s*第(\d+)部分.*$")
    nums = []
    for h, sec in parts:
        n = int(re.search(r"第(\d+)部分", h).group(1))
        nums.append(n)
        for f in PART_FIELDS:
            if not re.search(r"^\s*[-*]\s*%s\s*[:：]" % re.escape(f), sec, re.M):
                fails.append("第%d部分缺字段「%s」" % (n, f))
        m = re.search(r"^\s*[-*]\s*核心情绪\s*[:：]\s*(.+)$", sec, re.M)
        if m and not any(e in m.group(1) for e in EMOTIONS):
            warns.append("第%d部分核心情绪未命中情绪词表，须写具体情绪词" % n)
    if sorted(nums) != list(range(1, 11)):
        fails.append("10段剧情缺失或编号错误，当前编号：%s（需第1至第10部分）" % nums)
    if not re.search(r"后续必须保留", md):
        fails.append("缺少「后续必须保留」清单")
    if not re.search(r"允许彻底改变", md):
        fails.append("缺少「允许彻底改变」清单")
    return fails, warns

def main():
    if "--selftest" in sys.argv:
        base = ("# 拆解档案\n## 人物拆解\n### 人物1：李氏\n"
                + "".join("- %s：内容\n" % f for f in CHAR_FIELDS)
                + "### 人物2：王生\n" + "".join("- %s：内容\n" % f for f in CHAR_FIELDS))
        parts = "".join("### 第%d部分\n" % n + "".join("- %s：内容\n" % f for f in PART_FIELDS)
                        for n in range(1, 11))
        good = (base + "## 10段剧情拆解\n" + parts
                + "## 保留与改变清单\n### 后续必须保留\n- 人物底色\n### 允许彻底改变\n- 职业与年代\n")
        f1, _ = check(good)
        assert not f1, f1
        f2, _ = check(good.replace("- 核心爽点：内容\n", "", 1))
        assert f2, "故障注入未报错"
        print("SELFTEST PASS"); return 0
    if len(sys.argv) < 2:
        print("用法: python gate_stage1.py <拆解档案.md> [--no-chain] | --selftest"); return 2
    path = sys.argv[1]
    book_dir = os.path.dirname(os.path.abspath(path))
    fails, warns = check(open(path, encoding="utf-8").read())
    chain = []
    if "--no-chain" not in sys.argv:
        ok, msg = verify(book_dir, "第0步 切句", os.path.join(book_dir, "句槽.json"))
        if not ok:
            chain.append(msg)
    for w in warns: print("WARN", w)
    for f in fails + chain: print("FAIL", f)
    if fails or chain:
        print("G1 FAIL 共%d项" % (len(fails) + len(chain))); return 1
    log(book_dir, "第1步 G1 拆解", "gate_stage1.py", path,
        "PASS(%dWARN)" % len(warns) if warns else "PASS")
    print("G1 PASS%s" % ("（%d条WARN）" % len(warns) if warns else "")); return 0

if __name__ == "__main__":
    sys.exit(main())
