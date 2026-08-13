"""Stage 2 — Routing: routes files to parsers and records routing info."""
from __future__ import annotations

import asyncio
from app.observability import agent_span, set_span_attributes
from app.Agents.analyse_code_agent.graph.state import AnalyseAgentState
from app.Agents.analyse_code_agent.stages.stage_2_routing.parser_router import route_files
from app.Agents.analyse_code_agent.models.enums import ParserKey

async def run_routing(state: AnalyseAgentState):
    # Assume manifest is already in state from previous stage
    manifest = state["manifest"]
    # route_files is sync, so run in thread pool for async compatibility
    loop = asyncio.get_event_loop()
    routed = await loop.run_in_executor(None, route_files, manifest)
    return routed

async def stage_2_routing(state: AnalyseAgentState) -> AnalyseAgentState:
    with agent_span(
        "stage_2_routing",
        agent_name="analyse_code_agent",
        pipeline_id=state["run_id"],
        phase="routing",
    ):
        routed = await run_routing(state)
        parsers_used = list({str(rf.parser) for rf in routed})
        set_span_attributes(
            **{
                "agent.files_routed": len(routed),
                "agent.parsers_used": parsers_used,
            }
        )
        state["routed_files"] = routed
        state["parsers_used"] = parsers_used
        return state
