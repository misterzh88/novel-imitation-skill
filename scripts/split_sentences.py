# -*- coding: utf-8 -*-
"""G0 统一切句：句槽边界为 。！？，紧随其后的收尾引号并入当前槽。
CLI 默认先清洗原文（去抓取头部、章节序号行、全文完尾标）再切句，--no-clean 可关闭。
写盘后自动向 <书名>/门禁记录.md 追加第0步记录，--no-log 可关闭。
用法: python split_sentences.py <原文.txt> <输出.json> [--no-clean] [--no-log] | --selftest
"""
import json, os, re, sys

END = "。！？"
CLOSE = "”』」’'"

def split_sentences(text):
    text = re.sub(r"\s+", "", text or "")
    sents, buf, i, n = [], [], 0, len(text)
    while i < n:
        ch = text[i]
        buf.append(ch)
        if ch in END:
            j = i + 1
            while j < n and text[j] in CLOSE:
                buf.append(text[j]); j += 1
            i = j - 1
            sents.append("".join(buf)); buf = []
        i += 1
    if buf:
        sents.append("".join(buf))
    return sents

def analyze(text):
    out = []
    for k, s in enumerate(split_sentences(text), 1):
        out.append({
            "i": k,
            "text": s,
            "len": len(s),
            "dialogue": any(q in s for q in "“「『”』」’'"),
            "clauses": sum(s.count(c) for c in "，、；：…—"),
        })
    return out

def main():
    if "--selftest" in sys.argv:
        s = split_sentences("她站在门口，看了他一眼，最后什么都没说。“你去哪？”她问。雨还在下")
        assert len(s) == 4, s
        assert s[1] == "“你去哪？”" and s[2] == "她问。", s
        d = analyze("“你去哪？”她问。")
        assert d[0]["dialogue"] and not d[1]["dialogue"]
        print("SELFTEST PASS"); return 0
    if len(sys.argv) < 3:
        print("用法: python split_sentences.py <原文.txt> <输出.json> [--no-clean] | --selftest"); return 2
    text = open(sys.argv[1], encoding="utf-8").read()
    if "--no-clean" not in sys.argv:
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from clean_source import clean_text
            text, stat = clean_text(text)
            if any(stat.values()):
                print("已清洗：摘掉头部%d行 / 序号行%d / 尾标%d"
                      % (stat["header"], stat["num"], stat["tail"]))
        except ImportError:
            print("WARN 未找到 clean_source.py，按未清洗原文切句")
    data = analyze(text)
    with open(sys.argv[2], "w", encoding="utf-8") as f:
        json.dump({"total": len(data), "sentences": data}, f, ensure_ascii=False, indent=1)
    print("切句完成 共%d句 -> %s" % (len(data), sys.argv[2]))
    if "--no-log" not in sys.argv:
        try:
            sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
            from gate_log import log
            log(os.path.dirname(os.path.abspath(sys.argv[1])), "第0步 切句",
                "split_sentences.py", sys.argv[2], "PASS", "共%d句" % len(data))
        except Exception as e:
            print("WARN 门禁留痕失败：%s" % e)
    return 0

if __name__ == "__main__":
    sys.exit(main())
