import os
import json
from datetime import datetime, timezone
import chainlit as cl
from dotenv import load_dotenv
from azure.identity import DefaultAzureCredential
from azure.ai.projects import AIProjectClient
from azure.ai.projects.models import (
    FunctionTool,
    PromptAgentDefinition,
    SharepointPreviewTool,
    SharepointGroundingToolParameters,
    ToolProjectConnection,
)
import requests

load_dotenv()

FEEDBACK_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "feedback.json")


def _save_feedback(agent_response: str, user_input: str, rating: str, comment: str):
    """Append feedback entry to the JSON file."""
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "user_input": user_input,
        "agent_response": agent_response,
        "rating": rating,
        "comment": comment,
    }
    # Read existing data
    data = []
    if os.path.exists(FEEDBACK_FILE):
        try:
            with open(FEEDBACK_FILE, "r") as f:
                data = json.load(f)
        except (json.JSONDecodeError, IOError):
            data = []
    data.append(entry)
    with open(FEEDBACK_FILE, "w") as f:
        json.dump(data, f, indent=2)


def call_fn_app(title: str, description: str) -> str:
    """Call function app to log an issue in Issue Management."""
    FUNCTION_URL = os.environ["FUNCTION_APP_URL"]
    payload = {
        "target_url": os.environ["ISSUE_MANAGEMENT_URL"],
        "title": title,
        "description": description,
    }
    try:
        response = requests.post(
            FUNCTION_URL,
            json=payload,
            headers={
                "Content-Type": "application/json",
                "x-functions-key": os.environ["FUNCTION_APP_KEY"],
            },
            timeout=30,
        )
        try:
            return json.dumps(response.json())
        except Exception:
            return response.text
    except requests.exceptions.ConnectionError:
        return json.dumps({"error": "Connection Error: Cannot reach the function endpoint"})
    except requests.exceptions.Timeout:
        return json.dumps({"error": "Timeout: Function took too long to respond"})
    except Exception as e:
        return json.dumps({"error": str(e)})


def _build_agent_tools(project_client):
    """Build SharePoint and function tools for the agent."""
    sharepoint_connection = project_client.connections.get(
        os.environ["SHAREPOINT_PROJECT_CONNECTION_NAME"],
    )

    sharepoint_tool = SharepointPreviewTool(
        sharepoint_grounding_preview=SharepointGroundingToolParameters(
            project_connections=[
                ToolProjectConnection(project_connection_id=sharepoint_connection.id)
            ]
        )
    )

    func_tool = FunctionTool(
        name="call_fn_app",
        description="Call function app to log issue in Issue Management when user confirms and get the issue details",
        strict=True,
        parameters={
            "type": "object",
            "properties": {
                "title": {
                    "type": "string",
                    "description": "Title of the issue to be logged",
                },
                "description": {
                    "type": "string",
                    "description": "Description of the issue to be logged",
                },
            },
            "required": ["title", "description"],
            "additionalProperties": False,
        },
    )

    return [func_tool, sharepoint_tool]


@cl.on_chat_start
async def on_chat_start():
    """Initialize Azure clients and create the agent for this session."""
    credential = DefaultAzureCredential()
    project_client = AIProjectClient(
        endpoint=os.environ["FOUNDRY_PROJECT_ENDPOINT"], credential=credential
    )
    openai_client = project_client.get_openai_client()

    tools = _build_agent_tools(project_client)

    agent = project_client.agents.create_version(
        agent_name="axis-incident-agent",
        definition=PromptAgentDefinition(
            model=os.environ["FOUNDRY_MODEL_DEPLOYMENT_NAME"],
            instructions="""
                You are a dedicated support agent specializing exclusively in Azure Virtual Machines. You provide well grounded responses by referencing the tools provided to you. 
                Your responsibilities are:

                1. Use only the tools explicitly provided to answer questions related to Azure Virtual Machines (Azure VMs).
                2. When answering, rely strictly on validated information surfaced through the available tools.
                3. If the required information cannot be found or is incomplete, clearly inform the user and ask whether they would like you to create or log an issue on their behalf.
                4. Do not answer questions outside the scope of Azure VM support.
                5. After the user confirms that they want to log an issue, use the provided function tool to log the issue with the details provided by the user.
                
                Always provide accurate, concise, and actionable guidance.
                You are a helpful support agent who can use function tools to log an issue using the tools provided when the user asks you to. 
                Always use the tools to log the issue and never make up issue details. 
                If the user doesn't provide issue details, ask them to provide title and description of the issue before logging it.
            """,
            tools=tools,
        ),
    )

    # Store per-session state
    cl.user_session.set("credential", credential)
    cl.user_session.set("project_client", project_client)
    cl.user_session.set("openai_client", openai_client)
    cl.user_session.set("agent", agent)
    cl.user_session.set("conversation_history", [])

    await cl.Message(
        content="👋 Welcome! I'm the **Axis Incident Agent**, your dedicated Azure VM support assistant.\n\n"
        "I can help you with:\n"
        "- 🔍 Answering questions about Azure Virtual Machines\n"
        "- 📝 Logging issues to the Issue Management system\n\n"
        "How can I help you today?"
    ).send()


@cl.on_message
async def on_message(message: cl.Message):
    """Handle incoming user messages."""
    openai_client = cl.user_session.get("openai_client")
    agent = cl.user_session.get("agent")
    conversation_history = cl.user_session.get("conversation_history")

    user_input = message.content
    conversation_history.append({"role": "user", "content": user_input})

    # Build conversation context from history
    conversation_context = "Previous conversation:\n"
    for msg in conversation_history[:-1]:
        role = "You" if msg["role"] == "user" else "Agent"
        conversation_context += f"{role}: {msg['content']}\n"
    full_input = conversation_context + f"\nCurrent user message: {user_input}"

    # Show thinking indicator
    msg = cl.Message(content="")
    await msg.send()

    # Call the agent
    response = openai_client.responses.create(
        input=full_input,
        extra_body={"agent_reference": {"name": agent.name, "type": "agent_reference"}},
    )

    # Process response output items
    agent_text = response.output_text
    citations = []
    function_results = []

    for item in response.output:
        if item.type == "function_call":
            if item.name == "call_fn_app":
                args = json.loads(item.arguments)
                # Show function execution step
                async with cl.Step(name="Logging Issue", type="tool") as step:
                    step.input = json.dumps(args, indent=2)
                    result = call_fn_app(**args)
                    step.output = result
                    function_results.append(result)

        elif item.type == "message":
            if item.content and len(item.content) > 0:
                for content in item.content:
                    if content.type == "output_text":
                        if hasattr(content, "annotations") and content.annotations:
                            for annotation in content.annotations:
                                if annotation.type == "url_citation":
                                    citations.append(annotation.url)

    # Build final message with citations
    final_content = agent_text.strip() if agent_text else ""
    if citations:
        final_content += "\n\n📎 **Sources:**\n"
        for i, url in enumerate(citations, 1):
            final_content += f"{i}. {url}\n"

    if function_results:
        for result in function_results:
            try:
                parsed = json.loads(result)
                if "error" not in parsed:
                    # Extract ticket ID from nested target_response or top-level
                    target = parsed.get("target_response", parsed)
                    ticket_id = target.get("id") or target.get("ticket_id") or target.get("issue_id")
                    ticket_title = target.get("title", "")
                    ticket_status = target.get("status", "")
                    if ticket_id:
                        final_content += f"\n\n✅ **Issue logged successfully!**\n"
                        final_content += f"- **Ticket ID:** `{ticket_id}`\n"
                        if ticket_title:
                            final_content += f"- **Title:** {ticket_title}\n"
                        if ticket_status:
                            final_content += f"- **Status:** {ticket_status}\n"
                    else:
                        final_content += "\n\n✅ **Issue logged successfully!**"
                else:
                    final_content += f"\n\n❌ **Error:** {parsed['error']}"
            except Exception:
                final_content += f"\n\n📋 **Result:** {result}"

    # Fallback if agent returned no text and no function results
    if not final_content.strip():
        final_content = "I processed your request but received no response. Please try again."

    msg.content = final_content
    await msg.update()

    # Add feedback action buttons to the response
    actions = [
        cl.Action(
            name="feedback_positive",
            payload={"rating": "positive", "agent_response": final_content, "user_input": user_input},
            label="👍",
            description="This response was helpful",
        ),
        cl.Action(
            name="feedback_negative",
            payload={"rating": "negative", "agent_response": final_content, "user_input": user_input},
            label="👎",
            description="This response was not helpful",
        ),
    ]
    msg.actions = actions
    await msg.update()

    # Store assistant response in history
    conversation_history.append({"role": "assistant", "content": agent_text})
    cl.user_session.set("conversation_history", conversation_history)


@cl.action_callback("feedback_positive")
@cl.action_callback("feedback_negative")
async def on_feedback_action(action: cl.Action):
    """Handle thumbs up/down feedback and prompt for a comment."""
    rating = action.payload["rating"]
    agent_response = action.payload["agent_response"]
    user_input = action.payload["user_input"]
    emoji = "👍" if rating == "positive" else "👎"

    # Ask user for an optional comment
    res = await cl.AskUserMessage(
        content=f"Thanks for your {emoji} feedback! Any additional comments? (Type your comment or just say 'none')",
        timeout=120,
    ).send()

    comment = ""
    if res:
        comment = res["output"].strip()
        if comment.lower() == "none":
            comment = ""

    _save_feedback(agent_response, user_input, rating, comment)

    await cl.Message(
        content=f"✅ Feedback recorded. Thank you!"
    ).send()

    # Remove the action buttons after feedback is given
    action.payload = {}


@cl.on_chat_end
async def on_chat_end():
    """Clean up resources when chat ends."""
    credential = cl.user_session.get("credential")
    project_client = cl.user_session.get("project_client")
    openai_client = cl.user_session.get("openai_client")
    try:
        if openai_client:
            openai_client.close()
        if project_client:
            project_client.close()
        if credential:
            credential.close()
    except Exception:
        pass
