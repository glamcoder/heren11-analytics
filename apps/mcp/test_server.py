"""The MCP server as a client sees it. Needs the SDK: pip install -r apps/mcp/requirements.txt"""
import asyncio
import json
import logging
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "scripts")]
import server  # noqa: E402
import uvicorn  # noqa: E402
from mcp import Client  # noqa: E402
from starlette.testclient import TestClient  # noqa: E402
from test_tagger_access import checker, pass_for  # noqa: E402

ORIGIN = "https://mcp.example.org"
PING = {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
HEADERS = {"Accept": "application/json, text/event-stream", "Content-Type": "application/json"}


def loaded():
    source = server.Source(server.store.REPO)
    source.load()
    return source


class ToolsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app = server.make_app(loaded(), "127.0.0.1")
        cls.web = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="error"))
        cls.thread = threading.Thread(target=cls.web.run, daemon=True)
        cls.thread.start()
        end = time.monotonic() + 20
        while not cls.web.started and time.monotonic() < end:
            time.sleep(0.05)
        cls.url = f"http://127.0.0.1:{cls.web.servers[0].sockets[0].getsockname()[1]}/mcp"

    @classmethod
    def tearDownClass(cls):
        cls.web.should_exit = True
        cls.thread.join(10)

    def run_client(self, work, mode="auto"):
        async def go():
            async with Client(self.url, mode=mode) as client:
                return await work(client)
        return asyncio.run(go())

    def test_all_tools_answer_in_both_protocol_versions(self):
        calls = {"get_overview": {}, "list_matches": {"status": "planned"}, "get_match": {"match_id": "2017651"}, "get_standings": {"venue": "home"},
                 "get_team": {"team": "Jonas"}, "list_players": {}, "get_player_stats": {"players": [273], "group_by": "match"},
                 "get_rally_stats": {"on_court": [112], "group_by": ["rotation"], "serving": "them"},
                 "find_rallies": {"contact_player": 273, "contact_skill": "attack", "contact_result": "kill", "limit": 1},
                 "get_lineup": {"match_id": "2017564", "set_no": 5, "score_us": 10, "score_them": 6}, "search_reports": {"query": "serve"},
                 "query_data": {"sql": "SELECT count(*) FROM rallies"}}

        async def work(client):
            tools = {t.name: t for t in (await client.list_tools()).tools}
            planned = json.loads((await client.call_tool("list_matches", {"status": "planned"})).content[0].text)["matches"]
            league = [m["match_id"] for m in planned if m["competition"] == "league"]
            more = {"simulate_standings": {"results": [{"match_id": league[0], "home_sets": 4, "away_sets": 0}]}} if league else {}
            return tools, {n: await client.call_tool(n, a) for n, a in {**calls, **more}.items()}
        for mode in ("auto", "legacy"):
            tools, results = self.run_client(work, mode)
            self.assertEqual(set(tools), set(calls) | {"simulate_standings"})
            for name, result in results.items():
                self.assertFalse(result.is_error, f"{mode} {name}: {result.content}")
                self.assertIsInstance(json.loads(result.content[0].text), dict)
            for tool in tools.values():
                self.assertTrue(tool.annotations.read_only_hint, tool.name)
                self.assertTrue(tool.description, tool.name)

    def test_the_log_has_no_questions(self):
        self.assertFalse(logging.getLogger("mcp.server.mcpserver.server").isEnabledFor(logging.INFO))

    def test_errors_tell_the_model_what_to_change(self):
        async def work(client):
            return [await client.call_tool(*c) for c in (("get_team", {"team": "de where"}), ("query_data", {"sql": "DROP TABLE rallies"}),
                                                         ("get_rally_stats", {"group_by": ["moon"]}))]
        for result, text in zip(self.run_client(work), ("several teams", "only SELECT", "rotation")):
            self.assertTrue(result.is_error)
            self.assertIn(text, result.content[0].text)


class GateTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source = loaded()

    def client(self, check):
        return TestClient(server.make_app(self.source, "0.0.0.0", check, ORIGIN), base_url=ORIGIN)

    def test_only_a_valid_access_pass_gets_in(self):
        with self.client(checker()) as web:
            for headers in ({}, {"Cf-Access-Jwt-Assertion": "a.b.c"}, {"Cf-Access-Jwt-Assertion": pass_for(exp=time.time() - 600)},
                            {"Cf-Access-Jwt-Assertion": pass_for(aud=["cd" * 32])}, {"Authorization": f"Bearer {pass_for()}"}):
                for path in ("/mcp", "/", "/healthz/x"):
                    self.assertEqual(web.post(path, json=PING, headers={**HEADERS, **headers}).status_code, 401)
            self.assertEqual(web.get("/healthz").text, "ok")
            good = {**HEADERS, "Cf-Access-Jwt-Assertion": pass_for()}
            self.assertEqual(len(web.post("/mcp", json=PING, headers=good).json()["result"]["tools"]), 13)
            self.assertGreaterEqual(web.post("/mcp", json=PING, headers={**good, "Origin": "https://evil.example"}).status_code, 400)
            self.assertGreaterEqual(web.post("/mcp", json=PING, headers={**good, "Host": "evil.example"}).status_code, 400)

    def test_closed_without_a_sign_in_or_cloudflare(self):
        with self.client(None) as web:
            self.assertEqual(web.post("/mcp", json=PING, headers={**HEADERS, "Cf-Access-Jwt-Assertion": pass_for()}).status_code, 503)

        def down():
            raise OSError
        with self.client(checker(down)) as web:
            self.assertEqual(web.post("/mcp", json=PING, headers={**HEADERS, "Cf-Access-Jwt-Assertion": pass_for()}).status_code, 503)

    def test_wrong_settings_stop_the_server(self):
        self.assertEqual(server.main({"MCP_ACCESS_AUD": "x"}), 2)
        self.assertEqual(server.main({"MCP_ORIGIN": "http://mcp.example.org"}), 2)


class SourceTest(unittest.TestCase):
    def test_new_data_is_swapped_in_and_bad_data_is_not(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / "snapshot"
            for name in ("data", "reports"):
                shutil.copytree(server.store.REPO / name, root / name)
            shutil.copy(server.store.REPO / "team-profile.md", root)

            class Updater:
                info = {"sha": "1", "date": None}

                def current(self):
                    return root, self.info
            source = server.Source(server.store.REPO, Updater())
            self.assertTrue(source.load())
            self.assertFalse(source.load())
            first = source.current
            Updater.info = {"sha": "2", "date": None}
            self.assertTrue(source.load())
            self.assertEqual(source.current.revision["sha"], "2")
            self.assertTrue(first.get_overview()["matches"])  # an answer that is still running keeps its data
            good = (root / "data/normalized.json").read_text()
            (root / "data/normalized.json").write_text("{}")
            Updater.info = {"sha": "3", "date": None}
            self.assertFalse(source.load())
            self.assertEqual(source.current.revision["sha"], "2")
            fresh = server.Source(server.store.REPO, Updater())  # a restart on bad data falls back to the deployed copy
            self.assertTrue(fresh.load())
            self.assertTrue(fresh.current.list_players()["players"])
            (root / "data/normalized.json").write_text(good)
            self.assertTrue(source.load())  # the same commit is tried again
            self.assertEqual(source.current.revision["sha"], "3")


if __name__ == "__main__":
    unittest.main()
