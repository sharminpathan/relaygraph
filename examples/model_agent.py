"""Optional live example. Set OPENAI_API_KEY and RELAYGRAPH_MODEL yourself."""
import asyncio
import os
from relaygraph import Agent, Tool, ToolRegistry, OpenAICompatible

async def convert_celsius(celsius:float):
    return {"fahrenheit":celsius*9/5+32}
async def main():
    tool=Tool("convert_celsius","Convert degrees Celsius to Fahrenheit",
              {"type":"object","properties":{"celsius":{"type":"number"}},
               "required":["celsius"],"additionalProperties":False},convert_celsius)
    model=OpenAICompatible(model=os.environ["RELAYGRAPH_MODEL"])
    agent=Agent(model,ToolRegistry(tool),allowed=["convert_celsius"])
    print(await agent.run("Use the tool to convert 22 degrees Celsius."))
if __name__=="__main__":
    asyncio.run(main())
