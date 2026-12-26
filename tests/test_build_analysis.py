import json
import os
from copy import deepcopy
from unittest import TestCase
from unittest.mock import patch

from back.analysis_validator import validate, valid_points
from back.build_analysis import generate
from back.candidate_selector import select_candidates
from back.context_manager import compress, reanalysis
from back.groq_chat import stream_reply
from ui.analysis_cards import analysis_html
from ui.pokemon_types import STAT_NAMES


def fixture():
    build = dict(name="ガブリアス", showdown_id="garchomp", moves=["じしん", "つるぎのまい"],
                 nature="ようき", item="いのちのたま", item_id="lifeorb",
                 stat_points=dict(zip(STAT_NAMES, [0,32,0,0,2,32])),
                 actual_stats=dict(zip(STAT_NAMES, [183,182,115,90,107,169])))
    data = dict(selected=[build], statistics={}, profiles=[], build_evidence={})
    options = select_candidates(data)
    target = next(iter(options["threats"]))
    partner = next(iter(options["partners"]))
    raw = dict(features=[dict(category="attack", text="物理攻撃で突破を狙う型", emphasis=["物理攻撃"])],
               advice=dict(text="相手が交代しそうな場面で攻撃を強化しよう。"),
               threats=[dict(pokemon_id=target, badges=["weakness"], reason="弱点を突かれると不利。")],
               revision=dict(needed=True, changes=[dict(field="item", value="focussash",
                             target_ids=[target], reason="一撃に備える。", drawback="火力が下がる。")]),
               partners=[dict(pokemon_id=partner, badges=["defense"], basis=["item"],
                              covers="こおり", reason="こおりタイプの攻撃を交代で受けられる。")])
    return data, options, raw


class Store:
    def __init__(self):
        self.rows = []

    def messages(self, cid):
        return self.rows

    def save_analysis(self, cid, qid, answer, analysis):
        self.rows.append(dict(role="assistant", id=str(len(self.rows)), content=answer, analysis_data=analysis))
        return answer


@patch.dict(os.environ, {"LANGSMITH_TRACING":"false"})
class AnalysisTests(TestCase):
    def test_workflow(self):
        data, options, raw = fixture()
        store = Store()
        cards = []
        with patch("back.groq_chat.collect_opening_data", return_value=data), patch(
            "back.groq_chat._request_completion", return_value=(json.dumps(raw), None)
        ) as model:
            for q in [None, None, "question"]:
                if q:
                    store.rows.append(dict(role="user", content="もう一度分析して", id=q))
                self.assertEqual(list(stream_reply(store, "x", q, pokemon=data["selected"],
                                                   on_analysis=cards.append)), [])
            self.assertEqual(model.call_count, 2)
            self.assertEqual(cards[0], cards[1])
            self.assertEqual(len(cards), 3)
            self.assertEqual(cards[0]["missing"], [])
            html = analysis_html(cards[0], "fallback")
            headings = ["この型の特徴","アドバイス","苦手なポケモン","型の修正案","おすすめの味方ポケモン"]
            self.assertEqual(sorted(headings, key=html.index), headings)
            self.assertIn("修正後の型", html)
            self.assertIn("<del>", html)
            self.assertIn("lab-tip-trigger", html)
            self.assertEqual(analysis_html(None, "過去"), "<p>過去</p>\n")

    def test_repair(self):
        data, options, raw = fixture()
        raw["partners"][0]["basis"] = []
        responses = iter([json.dumps(raw), "bad", "{}"])
        a = generate(data, "", lambda *args, **kw: (next(responses), None), lambda _: None)
        self.assertEqual(a["missing"], ["partners"])
        self.assertEqual(a["retries"], 2)
        self.assertEqual(a["before"]["item"], "いのちのたま")
        self.assertEqual(a["after"]["item"], "きあいのタスキ")

    def test_validation(self):
        data, options, raw = fixture()
        before = data["selected"][0]
        for patch_data in [dict(field="ability", value="levitate"), dict(field="move", value="earthquake", slot=2),
                           dict(field="move", value="spore", slot=1), dict(target_ids=["unknown"]),
                           dict(field="sp", value=[32]*6), dict(value="unknown")]:
            bad = deepcopy(raw)
            bad["revision"]["changes"][0].update(patch_data)
            self.assertIn("revision", validate(bad, before, options)[1])
        raw["revision"]["changes"][0].update(field="nature", value="いじっぱり")
        raw["partners"][0]["basis"] = ["nature"]
        good, errors = validate(raw, before, options)
        self.assertFalse(errors)
        self.assertGreater(good["delta"]["こうげき"], 0)
        self.assertLess(good["delta"]["すばやさ"], 0)
        raw["revision"] = dict(needed=False, reason="長所を維持する。")
        raw["partners"][0]["basis"] = []
        self.assertEqual(validate(raw, before, options)[0]["after"], before)
        self.assertFalse(valid_points([True,0,0,0,0,0]))
        self.assertFalse(valid_points([33,0,0,0,0,0]))

    def test_only_verified_rows_survive(self):
        data, options, raw = fixture()
        raw["features"].append(dict(category="attack", text="{{move:dragonclaw}}で攻める"))
        raw["threats"].append(dict(pokemon_id="unknown", badges=["speed"], reason="速い"))
        a = generate(data, "", lambda *args, **kw: (json.dumps(raw), None), lambda _: None)
        self.assertEqual(len(a["features"]), 1)
        self.assertEqual(len(a["threats"]), 1)
        self.assertEqual(a["after"]["item"], "きあいのタスキ")
        self.assertEqual(len(a["partners"]), 1)

    def test_exclude_selected_partner(self):
        data, options, raw = fixture()
        chosen = raw["partners"][0]["pokemon_id"]
        data["selected"].append({"showdown_id": chosen})
        self.assertNotIn(chosen, select_candidates(data)["partners"])

    def test_history(self):
        rows = [dict(role="user", content="ガブリアスは不採用", position=0)]
        rows += [dict(role="assistant", content="長い回答"*400, position=i) for i in range(1,30)]
        result = compress(rows)
        self.assertIn("{{pokemon:garchomp}}", result["summary"]["rejected"])
        self.assertLess(result["after_chars"], result["before_chars"])
        self.assertTrue(reanalysis("この型を再分析して！"))
        self.assertFalse(reanalysis("再分析はまだしないで"))
        self.assertFalse(reanalysis("持ち物は何がいい？"))
