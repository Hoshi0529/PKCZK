"""Bound the model input without changing the transcript or the saved build."""
import json
import re

from langsmith import traceable

from back.entity_references import mentioned_entities


def reanalysis(question):
    text = re.sub(r"\s+", "", question)
    return bool(re.search(
        r"(?:再分析|再診断|(?:もう一度|もう一回|改めて).{0,24}(?:分析|診断)|分析し直)"
        r"(?:し直)?(?:して|してほしい|してください|してくれる|して下さい|をお願い(?:します)?|お願い(?:します)?|す|してみて)?[。!！?？]*$",
        text,
    ))


@traceable(name="Compress conversation history")
def compress(rows, previous=None, position=-1):
    previous = previous if isinstance(previous, dict) else {}
    summary = {}
    for k in ("accepted", "rejected", "requests"):
        values = previous.get(k)
        summary[k] = [v[:90] for v in values[-6:] if isinstance(v, str)] if isinstance(values, list) else []
    older = rows[:-7]
    for row in older:
        if row["role"] != "user" or row.get("position", 0) <= position:
            continue
        text = row["content"]
        summary["requests"] = [*summary["requests"][-3:], text[:90]]
        for clause in re.split("[。！？、\n]", text):
            choice = ("rejected" if re.search("不採用|採用しな|却下|外す|やめる|使わな", clause)
                      else "accepted" if re.search("採用した|採用する[。！]?$|採用します|に決めた", clause) else None)
            if choice:
                for ref in mentioned_entities(clause):
                    token = ref["reference"]
                    for values in (summary["accepted"], summary["rejected"]):
                        if token in values:
                            values.remove(token)
                    summary[choice] = [*summary[choice][-5:], token]
    recent = [{"role": r["role"], "content": r["content"]} for r in rows[-7:]]
    before = sum(len(r["content"]) for r in rows)
    budget = 5100
    for message in reversed(recent):
        message["content"] = message["content"][:max(0, budget)]
        budget -= len(message["content"])
    recent = [m for m in recent if m["content"]]
    return dict(summary=summary, recent=recent, before_chars=before,
                after_chars=sum(len(m["content"]) for m in recent) + len(json.dumps(summary, ensure_ascii=False)))
