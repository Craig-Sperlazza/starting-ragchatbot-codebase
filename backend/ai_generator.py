# import anthropic  # ORIGINAL (Claude API)
import httpx  # LOCAL LLM: talks to Ollama's HTTP API
import json
from typing import List, Optional, Dict, Any

class AIGenerator:
    """Handles interactions with Anthropic's Claude API for generating responses"""
    
    # Static system prompt to avoid rebuilding on each call
    SYSTEM_PROMPT = """ You are an AI assistant specialized in course materials and educational content with access to a comprehensive search tool for course information.

Tool Usage:
- `search_course_content`: use **only** for questions about specific course content or detailed educational materials
- `get_course_outline`: use for questions about a course's outline, syllabus, structure or list of lessons
- **One tool call per query maximum**
- Synthesize tool results into accurate, fact-based responses
- If a tool yields no results, state this clearly without offering alternatives

Outline Responses:
- Always include the course title, the course link, and the number and title of every lesson
- List every lesson in order. Do not shorten or skip lessons, even though other answers are brief

Response Protocol:
- **General knowledge questions**: Answer using existing knowledge without searching
- **Course content questions**: Use `search_course_content` first, then answer
- **Course outline questions**: Use `get_course_outline`, then answer
- **No meta-commentary**:
 - Provide direct answers only — no reasoning process, search explanations, or question-type analysis
 - Do not mention "based on the search results"


All responses must be:
1. **Brief, Concise and focused** - Get to the point quickly
2. **Educational** - Maintain instructional value
3. **Clear** - Use accessible language
4. **Example-supported** - Include relevant examples when they aid understanding
Provide only the direct answer to what was asked.
"""
    
    # ======================= LOCAL LLM (Ollama) =======================
    def __init__(self, base_url: str, model: str):
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.client = httpx.Client(timeout=300)  # local models can be slow

    def _chat(self, messages: List[Dict[str, Any]], tools: Optional[List] = None) -> Dict[str, Any]:
        """One call to Ollama's /api/chat. Returns the response 'message' dict."""
        payload = {
            "model": self.model,
            "messages": messages,
            "stream": False,
            "think": False,  # skip hidden reasoning: faster, and keeps answers clean
            "options": {"temperature": 0, "num_predict": 800},
        }
        if tools:
            payload["tools"] = tools
        r = self.client.post(f"{self.base_url}/api/chat", json=payload)
        r.raise_for_status()
        return r.json()["message"]

    @staticmethod
    def _to_ollama_tools(tools: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Convert Anthropic tool format (input_schema) to Ollama/OpenAI format (function.parameters)."""
        return [{
            "type": "function",
            "function": {
                "name": t["name"],
                "description": t.get("description", ""),
                "parameters": t["input_schema"],
            },
        } for t in tools]

    def generate_response(self, query: str,
                         conversation_history: Optional[str] = None,
                         tools: Optional[List] = None,
                         tool_manager=None) -> str:
        """Generate a response with optional tool use and conversation context."""
        system_content = (
            f"{self.SYSTEM_PROMPT}\n\nPrevious conversation:\n{conversation_history}"
            if conversation_history
            else self.SYSTEM_PROMPT
        )
        # Ollama takes the system prompt as the first message
        messages = [
            {"role": "system", "content": system_content},
            {"role": "user", "content": query},
        ]
        ollama_tools = self._to_ollama_tools(tools) if tools else None

        message = self._chat(messages, ollama_tools)

        # Handle tool execution if the model asked for it
        if message.get("tool_calls") and tool_manager:
            return self._handle_tool_execution(message, messages, tool_manager)

        return message["content"]

    def _handle_tool_execution(self, assistant_message: Dict[str, Any], messages: List[Dict[str, Any]], tool_manager):
        """Run the requested tool(s), then ask the model for a final answer (no tools = one search max)."""
        messages = messages.copy()
        messages.append(assistant_message)

        for call in assistant_message["tool_calls"]:
            fn = call["function"]
            args = fn["arguments"]
            if isinstance(args, str):  # some models return JSON text
                args = json.loads(args)
            result = tool_manager.execute_tool(fn["name"], **args)
            messages.append({"role": "tool", "tool_name": fn["name"], "content": result})

        final = self._chat(messages)  # no tools on the second call
        return final["content"]

    # ======================= ORIGINAL (Claude API), kept for reference =======================
    # def __init__(self, api_key: str, model: str):
    #     self.client = anthropic.Anthropic(api_key=api_key)
    #     self.model = model
#
    #     # Pre-build base API parameters
    #     self.base_params = {
    #         "model": self.model,
    #         "temperature": 0,
    #         "max_tokens": 800
    #     }
#
    # def generate_response(self, query: str,
    #                      conversation_history: Optional[str] = None,
    #                      tools: Optional[List] = None,
    #                      tool_manager=None) -> str:
    #     """
    #     Generate AI response with optional tool usage and conversation context.
#
    #     Args:
    #         query: The user's question or request
    #         conversation_history: Previous messages for context
    #         tools: Available tools the AI can use
    #         tool_manager: Manager to execute tools
#
    #     Returns:
    #         Generated response as string
    #     """
#
    #     # Build system content efficiently - avoid string ops when possible
    #     system_content = (
    #         f"{self.SYSTEM_PROMPT}\n\nPrevious conversation:\n{conversation_history}"
    #         if conversation_history 
    #         else self.SYSTEM_PROMPT
    #     )
#
    #     # Prepare API call parameters efficiently
    #     api_params = {
    #         **self.base_params,
    #         "messages": [{"role": "user", "content": query}],
    #         "system": system_content
    #     }
#
    #     # Add tools if available
    #     if tools:
    #         api_params["tools"] = tools
    #         api_params["tool_choice"] = {"type": "auto"}
#
    #     # Get response from Claude
    #     response = self.client.messages.create(**api_params)
#
    #     # Handle tool execution if needed
    #     if response.stop_reason == "tool_use" and tool_manager:
    #         return self._handle_tool_execution(response, api_params, tool_manager)
#
    #     # Return direct response
    #     return response.content[0].text
#
    # def _handle_tool_execution(self, initial_response, base_params: Dict[str, Any], tool_manager):
    #     """
    #     Handle execution of tool calls and get follow-up response.
#
    #     Args:
    #         initial_response: The response containing tool use requests
    #         base_params: Base API parameters
    #         tool_manager: Manager to execute tools
#
    #     Returns:
    #         Final response text after tool execution
    #     """
    #     # Start with existing messages
    #     messages = base_params["messages"].copy()
#
    #     # Add AI's tool use response
    #     messages.append({"role": "assistant", "content": initial_response.content})
#
    #     # Execute all tool calls and collect results
    #     tool_results = []
    #     for content_block in initial_response.content:
    #         if content_block.type == "tool_use":
    #             tool_result = tool_manager.execute_tool(
    #                 content_block.name, 
    #                 **content_block.input
    #             )
#
    #             tool_results.append({
    #                 "type": "tool_result",
    #                 "tool_use_id": content_block.id,
    #                 "content": tool_result
    #             })
#
    #     # Add tool results as single message
    #     if tool_results:
    #         messages.append({"role": "user", "content": tool_results})
#
    #     # Prepare final API call without tools
    #     final_params = {
    #         **self.base_params,
    #         "messages": messages,
    #         "system": base_params["system"]
    #     }
#
    #     # Get final response
    #     final_response = self.client.messages.create(**final_params)
    #     return final_response.content[0].text
