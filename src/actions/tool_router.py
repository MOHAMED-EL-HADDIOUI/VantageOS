"""
Tool Router

Routes actions to appropriate tools and external services.
Supports dynamic tool registration and vertical-specific toolchains.
"""

from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass, field
import logging
import asyncio

logger = logging.getLogger(__name__)


@dataclass
class ToolDefinition:
    """Definition of an available tool"""
    name: str
    description: str
    category: str  # 'data', 'communication', 'automation', 'analysis'
    handler: Callable
    parameters: Dict[str, Any] = field(default_factory=dict)
    returns: Dict[str, Any] = field(default_factory=dict)
    verticals: List[str] = field(default_factory=list)
    rate_limit: Optional[int] = None  # Requests per minute
    requires_auth: bool = False
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            'name': self.name,
            'description': self.description,
            'category': self.category,
            'parameters': self.parameters,
            'returns': self.returns,
            'verticals': self.verticals
        }


class ToolRouter:
    """
    Routes requests to appropriate tools and manages tool lifecycle
    
    Features:
    - Tool registration and discovery
    - Vertical-specific tool routing
    - Rate limiting
    - Authentication handling
    - Tool chaining
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.tools: Dict[str, ToolDefinition] = {}
        self.tools_by_category: Dict[str, List[str]] = {}
        self.tools_by_vertical: Dict[str, List[str]] = {}
        self.rate_limiters: Dict[str, Any] = {}
        
        logger.info("ToolRouter initialized")
    
    def register_tool(self, tool_def: ToolDefinition):
        """Register a tool"""
        self.tools[tool_def.name] = tool_def
        
        # Index by category
        if tool_def.category not in self.tools_by_category:
            self.tools_by_category[tool_def.category] = []
        self.tools_by_category[tool_def.category].append(tool_def.name)
        
        # Index by vertical
        for vertical in tool_def.verticals:
            if vertical not in self.tools_by_vertical:
                self.tools_by_vertical[vertical] = []
            self.tools_by_vertical[vertical].append(tool_def.name)
        
        # Setup rate limiter if needed
        if tool_def.rate_limit:
            self._setup_rate_limiter(tool_def.name, tool_def.rate_limit)
        
        logger.info(f"Registered tool: {tool_def.name} ({tool_def.category})")
    
    def _setup_rate_limiter(self, tool_name: str, limit: int):
        """Setup rate limiting for a tool"""
        # Simple token bucket implementation
        self.rate_limiters[tool_name] = {
            'tokens': limit,
            'max_tokens': limit,
            'last_update': asyncio.get_event_loop().time()
        }
    
    def _check_rate_limit(self, tool_name: str) -> bool:
        """Check if request is within rate limit"""
        if tool_name not in self.rate_limiters:
            return True
        
        limiter = self.rate_limiters[tool_name]
        now = asyncio.get_event_loop().time()
        
        # Replenish tokens (1 per second)
        elapsed = now - limiter['last_update']
        limiter['tokens'] = min(
            limiter['max_tokens'],
            limiter['tokens'] + elapsed
        )
        limiter['last_update'] = now
        
        if limiter['tokens'] >= 1:
            limiter['tokens'] -= 1
            return True
        
        return False
    
    def get_tool(self, name: str) -> Optional[ToolDefinition]:
        """Get tool definition by name"""
        return self.tools.get(name)
    
    def get_tools_for_vertical(self, vertical: str) -> List[ToolDefinition]:
        """Get all tools available for a vertical"""
        tool_names = self.tools_by_vertical.get(vertical, [])
        return [self.tools[name] for name in tool_names if name in self.tools]
    
    def get_tools_by_category(self, category: str) -> List[ToolDefinition]:
        """Get all tools in a category"""
        tool_names = self.tools_by_category.get(category, [])
        return [self.tools[name] for name in tool_names if name in self.tools]
    
    def list_tools(self, vertical: Optional[str] = None) -> List[Dict[str, Any]]:
        """List available tools, optionally filtered by vertical"""
        if vertical:
            tools = self.get_tools_for_vertical(vertical)
        else:
            tools = list(self.tools.values())
        
        return [tool.to_dict() for tool in tools]
    
    async def route(self, tool_name: str, input_data: Dict[str, Any],
                   context: Optional[Dict[str, Any]] = None) -> Any:
        """
        Route a request to the appropriate tool
        
        Args:
            tool_name: Name of the tool to use
            input_data: Input parameters for the tool
            context: Current session context
            
        Returns:
            Tool execution result
        """
        tool = self.get_tool(tool_name)
        
        if not tool:
            raise ValueError(f"Unknown tool: {tool_name}")
        
        # Check rate limit
        if not self._check_rate_limit(tool_name):
            raise Exception(f"Rate limit exceeded for tool: {tool_name}")
        
        # Check authentication if required
        if tool.requires_auth and not context.get('authenticated'):
            raise Exception(f"Authentication required for tool: {tool_name}")
        
        # Prepare input
        merged_input = {**input_data}
        if context:
            merged_input['context'] = context
        
        # Execute tool handler
        if asyncio.iscoroutinefunction(tool.handler):
            result = await tool.handler(**merged_input)
        else:
            result = tool.handler(**merged_input)
        
        return result
    
    async def chain_tools(self, tool_chain: List[Dict[str, Any]],
                         initial_input: Dict[str, Any],
                         context: Optional[Dict[str, Any]] = None) -> Any:
        """
        Execute a chain of tools, passing output from one to the next
        
        Args:
            tool_chain: List of tool specifications with optional transformations
            initial_input: Initial input data
            context: Session context
            
        Returns:
            Final result from the chain
        """
        current_data = initial_input
        
        for step in tool_chain:
            tool_name = step['tool']
            transform = step.get('transform')  # Optional transformation function
            
            # Apply transformation if specified
            if transform:
                current_data = transform(current_data)
            
            # Execute tool
            result = await self.route(tool_name, current_data, context)
            
            # Update current data for next step
            current_data = result if isinstance(result, dict) else {'result': result}
        
        return current_data
    
    def create_composite_tool(self, name: str, description: str,
                             tool_sequence: List[Dict[str, Any]],
                             verticals: Optional[List[str]] = None):
        """Create a composite tool from a sequence of tools"""
        
        async def composite_handler(**kwargs):
            return await self.chain_tools(tool_sequence, kwargs, kwargs.get('context'))
        
        tool_def = ToolDefinition(
            name=name,
            description=description,
            category='composite',
            handler=composite_handler,
            verticals=verticals or []
        )
        
        self.register_tool(tool_def)
        return tool_def


# Common tool handlers

async def database_query(query: str, source: str, **kwargs) -> Dict[str, Any]:
    """Query a database"""
    return {'results': [], 'query': query, 'source': source}

async def api_call(endpoint: str, method: str = 'GET', 
                  params: Optional[Dict] = None, **kwargs) -> Dict[str, Any]:
    """Make an API call"""
    return {'status': 200, 'endpoint': endpoint, 'method': method}

async def file_operation(operation: str, path: str, **kwargs) -> Dict[str, Any]:
    """Perform file operations"""
    return {'success': True, 'operation': operation, 'path': path}

async def send_message(recipient: str, message: str, 
                      channel: str = 'email', **kwargs) -> Dict[str, Any]:
    """Send a message via various channels"""
    return {'sent': True, 'recipient': recipient, 'channel': channel}

async def schedule_task(task_type: str, scheduled_time: str, 
                       params: Dict[str, Any], **kwargs) -> Dict[str, Any]:
    """Schedule a task for later execution"""
    return {'scheduled': True, 'task_type': task_type, 'time': scheduled_time}
