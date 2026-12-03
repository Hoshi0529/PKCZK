import json
import os
from unittest import TestCase
from unittest.mock import patch

from back.entity_references import (
    EntityTextStream, entity_id, entity_name, localize_entities, mentioned_entities, reference_errors,
)
from back.groq_chat import ChatError, stream_reply
from back.pcbd_tool import run_pcbd_tool
from test_battle_rag import MemoryStore


class EntityReferencesTest(TestCase):
    def test_roster_is_form_specific_and_independent_of_metadata(self):
        for form, name in (
            ("charizardmegax", "メガリザードンＸ"), ("charizardmegay", "メガリザードンＹ"),
            ("vivillon", "ビビヨン"), ("maushold", "イッカネズミ（３びきかぞく）"),
            ("mausholdfour", "イッカネズミ（４ひきかぞく）"), ("vivillonicysnow", "ビビヨン（ひょうせつのもよう）"),
        ):
            self.assertEqual(entity_id("pokemon", name), form)
            reference = "{{pokemon:" + form + "}}"
            self.assertEqual(reference_errors(reference), [])
            self.assertEqual(localize_entities(reference), name)
        self.assertEqual(mentioned_entities("メガリザードンＸの相棒は？")[0]["id"], "charizardmegax")
        self.assertIsNone(entity_id("pokemon", "mewtwo"))
        for draft in ("{{pokemon:mewtwo}}", "ミュウツーがおすすめ", "Mewtwo", "みゅうつー",
                      "{{ability:garchomp}}", "{{pokemon:garchomp", "技はじしん", "持ち物はLife Orb"):
            with self.subTest(draft=draft):
                self.assertTrue(reference_errors(draft))
        self.assertEqual(reference_errors("ゴースト技とノーマル・ゴーストの相性。"), [])

    def test_repair_precedes_display_save_and_replay(self):
        store = MemoryStore()
        drafts = iter(["相棒はミュウツーです。\n", "相棒は{{pokemon:garchomp}}です。"])

        def generate(messages, emit):
            draft = next(drafts)
            emit(draft)
            return draft, None

        with (
            patch.dict(os.environ, {"LANGSMITH_TRACING": "false"}),
            patch("back.groq_chat._request_tool_decision", return_value=(None, None)),
            patch("back.groq_chat._request_completion", side_effect=generate) as model,
        ):
            self.assertEqual(list(stream_reply(store, "thread", "question")), ["相棒はガブリアスです。"])
            self.assertEqual(list(stream_reply(store, "thread", "question")), ["相棒はガブリアスです。"])
            self.assertEqual(model.call_count, 2)
            self.assertEqual(store.history[-1]["content"], "相棒はガブリアスです。")

    def test_invalid_retry_emits_and_saves_nothing(self):
        store = MemoryStore()
        with (
            patch.dict(os.environ, {"LANGSMITH_TRACING": "false"}),
            patch("back.groq_chat._request_tool_decision", return_value=(None, None)),
            patch("back.groq_chat._request_completion", return_value=("{{pokemon:mewtwo}}", None)) as model,
        ):
            with self.assertRaisesRegex(ChatError, "対象一覧"):
                next(stream_reply(store, "thread", "question"))
            self.assertEqual(model.call_count, 2)
            self.assertEqual(len(store.history), 1)

    def test_unavailable_species_question_uses_catalog(self):
        store = MemoryStore()
        store.history[0]["content"] = "ミュウツーは使える？"
        with (
            patch.dict(os.environ, {"LANGSMITH_TRACING": "false"}),
            patch("back.groq_chat._request_tool_decision") as router,
            patch("back.groq_chat._request_completion") as model,
        ):
            self.assertEqual(list(stream_reply(store, "thread", "question")),
                             ["そのポケモンはポケモンチャンピオンズに登場しません。"])
            router.assert_not_called()
            model.assert_not_called()

    def test_out_of_roster_candidate_in_retrieved_evidence_is_excluded(self):
        store = MemoryStore()
        call = {"role": "assistant", "tool_calls": [{"id": "rules", "type": "function", "function":
                {"name": "search_battle_rules", "arguments": '{"query":"相棒候補"}'}}]}
        evidence = {"format": "Singles", "outside_scope": False, "evidence": [{
            "id": "partner", "kind": "build", "section": "相棒", "title": "相性",
            "url": "https://example.com/partners", "content": "相棒にはミュウツーがおすすめ。",
        }]}
        with (
            patch.dict(os.environ, {"LANGSMITH_TRACING": "false"}),
            patch("back.groq_chat._request_tool_decision", return_value=(call, None)),
            patch("back.groq_chat.search_request", return_value=evidence),
            patch("back.groq_chat._request_completion") as model,
        ):
            reply, = stream_reply(store, "thread", "question")
            self.assertNotIn("ミュウツー", reply)
            self.assertIn("資料は見つかりません", reply)
            model.assert_not_called()

    def test_dictionary_ids_and_type_specific_unknown_names(self):
        for kind, name, showdown_id, japanese in (
            ("move", "Shadow Sneak", "shadowsneak", "かげうち"),
            ("move", "Will O Wisp", "willowisp", "おにび"),
            ("move", "Taunt", "taunt", "ちょうはつ"),
            ("ability", "Disguise", "disguise", "ばけのかわ"),
            ("item", "Life Orb", "lifeorb", "いのちのたま"),
            ("item", "こだわりスカーフ", "choicescarf", "こだわりスカーフ"),
        ):
            with self.subTest(kind=kind, name=name):
                self.assertEqual(entity_id(kind, name), showdown_id)
                self.assertEqual(entity_name(kind, showdown_id), japanese)
        self.assertEqual(localize_entities(
            "{{move:unknown}} / {{ability:unknown}} / {{item:unknown}} / {{move:disguise}}"
        ), "技名未登録 / 特性名未登録 / 持ち物名未登録 / 技名未登録")
        self.assertEqual(localize_entities("ミミッキュ（{{showdown_id:mimikyu}}）"), "ミミッキュ（ミミッキュ）")

    def test_question_names_are_resolved_before_the_llm_selects_ids(self):
        refs = mentioned_entities("かげうちとおにび、ばけのかわ、Life Orbについて")
        self.assertEqual({(row["kind"], row["id"]) for row in refs}, {
            ("move", "shadowsneak"), ("move", "willowisp"),
            ("ability", "disguise"), ("item", "lifeorb"),
        })
        willowisp = next(row for row in refs if row["id"] == "willowisp")
        self.assertEqual(willowisp["move_stats"]["accuracy_label"], "85%")

    def test_streaming_tables_and_prose_resolve_each_split_reference(self):
        raw = (
            "| 技 | 特性 | 持ち物 |\n| --- | --- | --- |\n"
            "| {{move:shadowsneak}} | {{ability:disguise}} | {{item:lifeorb}} |\n"
            "{{ability:disguise}}と{{item:lifeorb}}を考慮し、{{move:willowisp}}も候補です。"
        )
        chunks = []
        stream = EntityTextStream(chunks.append)
        for char in raw:
            stream.feed(char)
        answer = stream.finish()
        self.assertEqual("".join(chunks), answer)
        self.assertIn("| かげうち | ばけのかわ | いのちのたま |", answer)
        self.assertIn("ばけのかわといのちのたまを考慮し、おにびも候補です。", answer)
        self.assertNotIn("{{", answer)
        self.assertNotIn("shadowsneak", answer)
        self.assertTrue(all("{{" not in chunk for chunk in chunks))

    def test_code_identifiers_survive_streaming_and_final_normalization(self):
        raw = "説明は {{move:protect}}。\n\x60\x60\x60python\nProtect = 'lifeorb'\n\x60\x60\x60\n"
        chunks = []
        stream = EntityTextStream(chunks.append)
        for char in raw:
            stream.feed(char)
        rendered = stream.finish()
        self.assertIn("説明は まもる。", rendered)
        self.assertIn("Protect = 'lifeorb'", rendered)
        self.assertEqual("".join(chunks), rendered)
        self.assertEqual(localize_entities(rendered), rendered)

    def test_legacy_english_names_are_normalized_and_source_urls_preserved(self):
        raw = (
            "Shadow Sneak / Will-O-Wisp / Protect / Disguise / Life Orb / King's Rock\n"
            "[Protect](https://example.com/moves/protect)\n"
            "IDの例は `move_id = 'protect'`。"
        )
        answer = localize_entities(raw)
        self.assertIn("かげうち / おにび / まもる / ばけのかわ / いのちのたま / おうじゃのしるし", answer)
        self.assertIn("[まもる](https://example.com/moves/protect)", answer)
        self.assertIn("`move_id = 'protect'`", answer)
        self.assertEqual(localize_entities(answer), answer)
        self.assertNotIn("{{", localize_entities("候補は{{move:shado"))

    def test_recommendation_response_and_reopen_use_the_same_localized_text(self):
        store = MemoryStore()
        store.history[0]["content"] = "ほかの技の候補はありますか ミミッキュの"
        raw = "{{move:shadowsneak}}と{{move:willowisp}}が候補です。\n{{ability:disguise}}と{{item:lifeorb}}も考慮します。"

        def generate(messages, emit):
            self.assertIn("{{move:shadowsneak}}", messages[0]["content"])
            for char in raw:
                emit(char)
            return raw, None

        with (
            patch.dict(os.environ, {"LANGSMITH_TRACING": "false"}),
            patch("back.groq_chat._request_tool_decision", return_value=(None, None)),
            patch("back.groq_chat._request_completion", side_effect=generate) as completion,
        ):
            reply = "".join(stream_reply(store, "thread", "question"))
            self.assertEqual(store.history[-1]["content"], reply)
            self.assertEqual(list(stream_reply(store, "thread", "question")), [reply])
            completion.assert_called_once()
        self.assertEqual(reply, "かげうちとおにびが候補です。\nばけのかわといのちのたまも考慮します。")

    def test_pcbd_provides_move_ability_and_item_ids(self):
        data = {"season": "Current", "rows": [
            {"category": "move", "name": "Shadow Sneak", "rank": 1, "percentage": "80%"},
            {"category": "ability", "name": "Disguise", "rank": 1, "percentage": "100%"},
            {"category": "held_item", "name": "Life Orb", "rank": 1, "percentage": "40%"},
            {"category": "teammate", "name": "Mega Charizard X", "rank": 1, "percentage": "30%"},
            {"category": "teammate", "name": "Mewtwo", "rank": 2, "percentage": "10%"},
        ]}
        with (
            patch.dict(os.environ, {"LANGSMITH_TRACING": "false"}),
            patch("back.pcbd_tool.fetch_pokemon_battle_data", return_value=data),
        ):
            result = run_pcbd_tool(json.dumps({
                "showdown_ids": ["mimikyu"], "categories": ["move", "ability", "held_item", "teammate"],
            }), ["mimikyu"])
        categories = result["results"][0]["categories"]
        self.assertEqual(categories["move"][0]["move_id"], "shadowsneak")
        self.assertEqual(categories["ability"][0]["ability_id"], "disguise")
        self.assertEqual(categories["held_item"][0]["item_id"], "lifeorb")
        self.assertEqual([row["pokemon_id"] for row in categories["teammate"]], ["charizardmegax"])

    def test_rag_explanations_use_dictionary_names_without_rewriting_links(self):
        store = MemoryStore()
        request = {
            "role": "assistant",
            "tool_calls": [{
                "id": "rules", "type": "function",
                "function": {"name": "search_battle_rules", "arguments": '{"query":"Disguise"}'},
            }],
        }
        source = {
            "id": "rule", "kind": "official", "title": "Protect の資料", "section": "説明",
            "url": "https://example.com/protect",
            "content": "Disguise、Life Orb、Shadow Sneakについて確認した資料。",
        }
        with (
            patch.dict(os.environ, {"LANGSMITH_TRACING": "false"}),
            patch("back.groq_chat._request_tool_decision", return_value=(request, None)),
            patch("back.groq_chat.search_request", return_value={
                "format": "Singles", "outside_scope": False, "evidence": [source],
            }),
            patch("back.groq_chat._request_completion", return_value=(
                '[{"section":"conclusion","sources":["rule"]}]', None,
            )),
        ):
            reply, = stream_reply(store, "thread", "question")
        self.assertIn("ばけのかわ、いのちのたま、かげうち", reply)
        self.assertIn("まもる の資料", reply)
        self.assertIn("https://example.com/protect", reply)
        self.assertEqual(store.history[-1]["content"], reply)
