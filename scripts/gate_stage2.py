# -*- coding: utf-8 -*-
"""G2 阶段2剧情圣经门禁：结构完整性 + 事件类别同源 + 剧情锁字段。
用法: python gate_stage2.py <剧情圣经.md> [--no-chain] | --selftest
--no-chain 跳过上游 G1 记录校验（只用于存量产物）。PASS 后自动追加门禁记录。
FAIL 退出码1。
"""
import re, sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from event_types import match as match_events
from gate_log import log, verify

CHAR_FIELDS = ["原社会位置", "新身份", "新社会位置", "为什么同源"]
REL_FIELDS = ["新关系起点", "新权力差", "新吸引机制", "新冲突机制", "新关系推进顺序"]
PART_FIELDS = ["原事件本体", "事件类别", "必须继承", "允许改变", "候选A", "候选B", "候选C", "最终选择",
               "新事件完整大纲", "因果链", "关系变化", "情绪轨迹", "结束状态", "与下一段接口",
               "机械换皮检查", "偏离过远检查", "第三阶段适配检查"]
LOCK_FIELDS = ["世界背景", "时代", "核心人物", "人物身份", "人物社会位置", "人物核心处境", "人物底色",
               "人物关系", "核心秘密", "核心欲望", "核心恐惧", "身份曝光方式", "核心背叛",
               "最低谷", "高潮", "最终选择", "结局方向"]

def _sections(md, pat):
    ms = list(re.finditer(pat, md, re.M))
    out = []
    for k, m in enumerate(ms):
        end = ms[k + 1].start() if k + 1 < len(ms) else len(md)
        out.append((m.group(), md[m.start():end]))
    return out

def check(md):
    fails, warns = [], []
    m = re.search(r"^##\s*第一部分[：:]\s*人物同源重构", md, re.M)
    if not m:
        fails.append("缺少「## 第一部分：人物同源重构」")
    chars = _sections(md, r"^###\s*人物[：:].*$")
    if len(chars) < 2:
        fails.append("人物同源重构不足2人，当前%d人（格式：### 人物：新名）" % len(chars))
    for h, sec in chars:
        name = h.split("：")[-1].strip()
        for f in CHAR_FIELDS:
            if not re.search(r"^\s*[-*]\s*%s\s*[:：]" % re.escape(f), sec, re.M):
                fails.append("人物[%s]缺字段「%s」" % (name, f))
    if not re.search(r"^##\s*第二部分[：:]\s*人物关系同轨结构", md, re.M):
        fails.append("缺少「## 第二部分：人物关系同轨结构」")
    rels = _sections(md, r"^###\s*关系[：:].*$")
    if len(rels) < 1:
        fails.append("缺少至少一组核心关系（格式：### 关系：A-B）")
    for h, sec in rels:
        name = h.split("：")[-1].strip()
        for f in REL_FIELDS:
            if not re.search(r"^\s*[-*]\s*%s\s*[:：]" % re.escape(f), sec, re.M):
                fails.append("关系[%s]缺字段「%s」" % (name, f))
    if not re.search(r"^##\s*第三部分[：:]\s*逐段同轨重构", md, re.M):
        fails.append("缺少「## 第三部分：逐段同轨重构」")
    parts = _sections(md, r"^###\s*第(\d+)部分.*$")
    nums = []
    for h, sec in parts:
        n = int(re.search(r"第(\d+)部分", h).group(1))
        nums.append(n)
        for f in PART_FIELDS:
            if not re.search(r"^\s*[-*]\s*%s\s*[:：]" % re.escape(f), sec, re.M):
                fails.append("第%d部分缺字段「%s」" % (n, f))
        m = re.search(r"^\s*[-*]\s*事件类别\s*[:：]\s*(.+)$", sec, re.M)
        if m and not match_events(m.group(1)):
            fails.append("第%d部分事件类别[%s]未命中事件类型词表" % (n, m.group(1).strip()))
    if sorted(nums) != list(range(1, 11)):
        fails.append("逐段重构缺失或编号错误，当前编号：%s（需第1至第10部分）" % nums)
    m = re.search(r"^#{1,2}\s*第三阶段剧情锁\s*$", md, re.M)
    if not m:
        fails.append("缺少「第三阶段剧情锁」")
    else:
        lock = md[m.start():]
        for f in LOCK_FIELDS:
            if not re.search(r"^\s*[-*]\s*%s\s*[:：]" % re.escape(f), lock, re.M):
                fails.append("剧情锁缺字段「%s」" % f)
    return fails, warns

def main():
    if "--selftest" in sys.argv:
        chars = "".join("### 人物：新名%d\n" % i + "".join("- %s：内容\n" % f for f in CHAR_FIELDS) for i in (1, 2))
        rels = "### 关系：甲-乙\n" + "".join("- %s：内容\n" % f for f in REL_FIELDS)
        parts = "".join("### 第%d部分\n" % n
                        + "".join("- %s：内容\n" % f for f in PART_FIELDS).replace("- 事件类别：内容", "- 事件类别：追逐与脱险")
                        for n in range(1, 11))
        lock = "# 第三阶段剧情锁\n" + "".join("- %s：内容\n" % f for f in LOCK_FIELDS)
        good = ("# 新小说同轨剧情圣经\n## 第一部分：人物同源重构\n" + chars
                + "## 第二部分：人物关系同轨结构\n" + rels
                + "## 第三部分：逐段同轨重构\n" + parts + lock)
        f1, _ = check(good)
        assert not f1, f1
        f2, _ = check(good.replace("- 候选C：内容\n", "", 1))
        assert f2, "故障注入1未报错"
        f3, _ = check(good.replace("- 事件类别：追逐与脱险", "- 事件类别：某种氛围", 1))
        assert f3, "故障注入2未报错"
        print("SELFTEST PASS"); return 0
    if len(sys.argv) < 2:
        print("用法: python gate_stage2.py <剧情圣经.md> [--no-chain] | --selftest"); return 2
    path = sys.argv[1]
    book_dir = os.path.dirname(os.path.abspath(path))
    fails, warns = check(open(path, encoding="utf-8").read())
    chain = []
    if "--no-chain" not in sys.argv:
        ok, msg = verify(book_dir, "第1步 G1 拆解", os.path.join(book_dir, "拆解档案.md"))
        if not ok:
            chain.append(msg)
    for w in warns: print("WARN", w)
    for f in fails + chain: print("FAIL", f)
    if fails or chain:
        print("G2 FAIL 共%d项" % (len(fails) + len(chain))); return 1
    log(book_dir, "第2步 G2 剧情", "gate_stage2.py", path, "PASS")
    print("G2 PASS"); return 0

if __name__ == "__main__":
    sys.exit(main())
