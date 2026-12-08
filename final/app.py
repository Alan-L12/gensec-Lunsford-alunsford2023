# Author: Alan Lunsford (FAU ID: alunsford2023)
"""
Main Multi-Server MCP Client Application for the Final Project.
Connects to two custom MCP servers (ThreatIntel-MCP-Server and DefenseOps-MCP-Server)
and applies reusable SOC triage skills to investigate threats and automate containment.
"""

import asyncio
import os
import sys
import warnings
from pathlib import Path
from dotenv import load_dotenv
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_mcp_adapters.client import MultiServerMCPClient
from langgraph.prebuilt import create_react_agent
from skills import get_system_prompt, list_available_skills

warnings.filterwarnings("ignore")

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

CANDIDATE_MODELS = [
    "gemini-3.5-flash-lite",
    "gemini-3.1-flash-lite",
    "gemini-3.5-flash",
]

DEMO_PROMPTS = [
    "Investigate IP 45.33.32.156 using threat intelligence tools and assess its risk level.",
    "Analyze sample_auth.log for brute-force activity and leaked keys. Block any confirmed external attacker IP and rotate any exposed key.",
    "Check threat intelligence for internal IP 192.168.1.45 and explain what limitations apply to public OSINT lookups and our local firewall simulation.",
]


def get_llm(model_name: str) -> ChatGoogleGenerativeAI:
    """Initialize the Gemini chat model using environment variables."""
    api_key = os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("Missing GOOGLE_API_KEY or GEMINI_API_KEY in final/.env")
    return ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        vertexai=False,
        temperature=0,
    )


def extract_text(content) -> str:
    """Extract clean text from LangChain response content blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts = [block.get("text", "") for block in content if isinstance(block, dict)]
        return "\n".join(p for p in parts if p)
    return str(content)


async def run_prompt(agent, prompt: str) -> str:
    """Execute a single prompt against the MCP agent and return the final reply."""
    result = await agent.ainvoke(
        {
            "messages": [
                {"role": "system", "content": get_system_prompt()},
                {"role": "user", "content": prompt},
            ]
        }
    )
    return extract_text(result["messages"][-1].content)


async def main() -> None:
    """Start both custom MCP servers, bind tools to the agent, and run demo or interactive mode."""
    server_config = {
        "threat_intel": {
            "command": sys.executable,
            "args": [str(BASE_DIR / "threat_intel_server.py")],
            "transport": "stdio",
        },
        "defense_ops": {
            "command": sys.executable,
            "args": [str(BASE_DIR / "defense_ops_server.py")],
            "transport": "stdio",
        },
    }

    print(f"Loaded SOC Triage Skills: {', '.join(list_available_skills())}")
    client = MultiServerMCPClient(server_config)
    tools = await client.get_tools()
    print(f"Connected MCP Tools ({len(tools)}): {[t.name for t in tools]}\n")

    agent = None
    for model_name in CANDIDATE_MODELS:
        try:
            llm = get_llm(model_name)
            agent = create_react_agent(llm, tools)
            print(f"Active Model: {model_name}\n" + "=" * 60)
            break
        except Exception as exc:
            print(f"Skipping {model_name}: {exc}")

    if agent is None:
        raise RuntimeError("No candidate Gemini model could be initialized.")

    if "--demo" in sys.argv:
        for idx, prompt in enumerate(DEMO_PROMPTS, start=1):
            print(f"\n[DEMO PROMPT {idx}]\nUser: {prompt}\n")
            reply = await run_prompt(agent, prompt)
            print(f"Agent:\n{reply}\n" + "-" * 60)
    else:
        print("Interactive SOC Agent ready. Type 'exit' to quit.\n")
        while True:
            user_input = input("Prompt > ").strip()
            if user_input.lower() in {"exit", "quit"}:
                break
            if not user_input:
                continue
            reply = await run_prompt(agent, user_input)
            print(f"\nAgent:\n{reply}\n" + "-" * 60)


if __name__ == "__main__":
    asyncio.run(main())
