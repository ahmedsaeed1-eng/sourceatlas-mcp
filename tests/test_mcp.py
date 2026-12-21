import json
import sys
import unittest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

class MCPIntegration(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_session(self):
        record={"title":"Public report","url":"https://example.org/report","published":"2024-01-01"}
        async with stdio_client(StdioServerParameters(command=sys.executable,args=["-m","sourceatlas_mcp"])) as (reader,writer):
            async with ClientSession(reader,writer) as session:
                await session.initialize()
                tools=await session.list_tools()
                self.assertEqual({t.name for t in tools.tools},{"normalize_source","group_sources","format_citation","check_recency","build_evidence_table"})
                for name,args,needle in [
                    ("normalize_source",{"record":record},"example.org/report"),
                    ("group_sources",{"records":[record,record]},"unique_count"),
                    ("format_citation",{"record":record},"Public report"),
                    ("check_recency",{"records":[record],"as_of":"2025-01-01"},"stale"),
                    ("build_evidence_table",{"records":[record]},"Evidence inventory"),
                ]:
                    result=await session.call_tool(name,args)
                    self.assertFalse(result.isError,result)
                    self.assertIn(needle,str(result.content))
                conflicting = {**record, "published": "2024-01-02"}
                result = await session.call_tool("check_recency", {"records":[record, conflicting], "as_of":"2025-01-01"})
                self.assertFalse(result.isError, result)
                item = json.loads(result.content[0].text)["items"][0]
                self.assertEqual(item["member_indexes"], [0, 1])
                self.assertEqual(item["recency"], "conflicting")
                self.assertIsNone(item["age_days"])
                bad=await session.call_tool("normalize_source",{"record":{"title":"Bad","url":"http://localhost"}})
                self.assertTrue(bad.isError)
