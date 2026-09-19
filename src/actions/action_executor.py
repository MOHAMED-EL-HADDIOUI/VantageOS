"""
Action Executor

Executes actions based on multimodal input interpretation.
Supports synchronous and asynchronous action execution with error handling.
"""

from typing import Dict, Any, Optional, List, Callable
from dataclasses import dataclass, field
from datetime import datetime
import logging
import asyncio

logger = logging.getLogger(__name__)


@dataclass
class ActionResult:
    """Result of an action execution"""
    success: bool
    action_type: str
    result_data: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    execution_time_ms: float = 0.0
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ActionDefinition:
    """Definition of an executable action"""
    name: str
    description: str
    handler: Callable
    parameters: Dict[str, Any] = field(default_factory=dict)
    verticals: List[str] = field(default_factory=list)  # Which verticals can use this
    requires_confirmation: bool = False
    timeout_seconds: float = 30.0


class ActionRegistry:
    """Registry for available actions"""
    
    def __init__(self):
        self.actions: Dict[str, ActionDefinition] = {}
        self.vertical_actions: Dict[str, List[str]] = {}
    
    def register(self, action_def: ActionDefinition):
        """Register an action"""
        self.actions[action_def.name] = action_def
        
        # Index by vertical
        for vertical in action_def.verticals:
            if vertical not in self.vertical_actions:
                self.vertical_actions[vertical] = []
            self.vertical_actions[vertical].append(action_def.name)
        
        logger.info(f"Registered action: {action_def.name}")
    
    def get_action(self, name: str) -> Optional[ActionDefinition]:
        """Get action definition by name"""
        return self.actions.get(name)
    
    def get_actions_for_vertical(self, vertical: str) -> List[ActionDefinition]:
        """Get all actions available for a vertical"""
        action_names = self.vertical_actions.get(vertical, [])
        return [self.actions[name] for name in action_names if name in self.actions]
    
    def list_actions(self) -> List[str]:
        """List all registered action names"""
        return list(self.actions.keys())


class ActionExecutor:
    """
    Executes actions based on interpreted intents
    
    Features:
    - Action routing and execution
    - Confirmation handling for sensitive actions
    - Timeout management
    - Error recovery
    - Execution logging
    """
    
    def __init__(self, config: Optional[Dict[str, Any]] = None):
        self.config = config or {}
        self.registry = ActionRegistry()
        self.execution_history: List[Dict[str, Any]] = []
        self.max_history_size = self.config.get('max_history', 100)
        self.require_confirmation_types = self.config.get(
            'require_confirmation', 
            ['delete', 'purchase', 'send_message']
        )
        
        logger.info("ActionExecutor initialized")
    
    def register_action(self, name: str, description: str, handler: Callable,
                       parameters: Optional[Dict[str, Any]] = None,
                       verticals: Optional[List[str]] = None,
                       requires_confirmation: bool = False,
                       timeout_seconds: float = 30.0):
        """Register a new action"""
        action_def = ActionDefinition(
            name=name,
            description=description,
            handler=handler,
            parameters=parameters or {},
            verticals=verticals or [],
            requires_confirmation=requires_confirmation,
            timeout_seconds=timeout_seconds
        )
        self.registry.register(action_def)
    
    async def execute(self, action: Dict[str, Any], 
                     context: Optional[Dict[str, Any]] = None,
                     confirmed: bool = False) -> ActionResult:
        """
        Execute an action
        
        Args:
            action: Action specification with type and payload
            context: Current session context
            confirmed: Whether user has confirmed (for sensitive actions)
            
        Returns:
            ActionResult with success status and result data
        """
        action_type = action.get('type')
        payload = action.get('payload', {})
        
        start_time = datetime.now()
        
        # Look up action definition
        action_def = self.registry.get_action(action_type)
        
        if not action_def:
            return ActionResult(
                success=False,
                action_type=action_type,
                error=f"Unknown action type: {action_type}"
            )
        
        # Check if confirmation is needed
        if action_def.requires_confirmation and not confirmed:
            return ActionResult(
                success=False,
                action_type=action_type,
                result_data={'requires_confirmation': True},
                metadata={'confirmation_prompt': f"Confirm {action_def.description}?"}
            )
        
        # Execute the action with timeout
        try:
            result = await asyncio.wait_for(
                self._execute_handler(action_def, payload, context),
                timeout=action_def.timeout_seconds
            )
            
            execution_time = (datetime.now() - start_time).total_seconds() * 1000
            
            action_result = ActionResult(
                success=True,
                action_type=action_type,
                result_data=result,
                execution_time_ms=execution_time
            )
            
            # Log execution
            self._log_execution(action_type, payload, action_result)
            
            return action_result
            
        except asyncio.TimeoutError:
            return ActionResult(
                success=False,
                action_type=action_type,
                error=f"Action timed out after {action_def.timeout_seconds}s"
            )
        except Exception as e:
            logger.error(f"Action execution failed: {e}")
            return ActionResult(
                success=False,
                action_type=action_type,
                error=str(e)
            )
    
    async def _execute_handler(self, action_def: ActionDefinition,
                              payload: Dict[str, Any],
                              context: Optional[Dict[str, Any]]) -> Any:
        """Execute the action handler"""
        # Merge payload with context if available
        if context:
            payload['context'] = context
        
        # Execute handler (can be sync or async)
        if asyncio.iscoroutinefunction(action_def.handler):
            return await action_def.handler(**payload)
        else:
            return action_def.handler(**payload)
    
    def _log_execution(self, action_type: str, payload: Dict[str, Any],
                      result: ActionResult):
        """Log action execution for debugging and analytics"""
        entry = {
            'timestamp': datetime.now().isoformat(),
            'action_type': action_type,
            'payload_summary': {k: str(v)[:50] for k, v in payload.items()},
            'success': result.success,
            'execution_time_ms': result.execution_time_ms
        }
        
        self.execution_history.append(entry)
        
        # Trim history if needed
        if len(self.execution_history) > self.max_history_size:
            self.execution_history = self.execution_history[-self.max_history_size:]
    
    async def execute_batch(self, actions: List[Dict[str, Any]],
                           context: Optional[Dict[str, Any]] = None,
                           stop_on_error: bool = False) -> List[ActionResult]:
        """Execute multiple actions in sequence"""
        results = []
        
        for action in actions:
            result = await self.execute(action, context)
            results.append(result)
            
            if stop_on_error and not result.success:
                break
        
        return results
    
    async def execute_parallel(self, actions: List[Dict[str, Any]],
                              context: Optional[Dict[str, Any]] = None) -> List[ActionResult]:
        """Execute multiple actions in parallel"""
        tasks = [self.execute(action, context) for action in actions]
        return await asyncio.gather(*tasks)
    
    def get_execution_history(self, limit: int = 10) -> List[Dict[str, Any]]:
        """Get recent execution history"""
        return self.execution_history[-limit:]
    
    def get_stats(self) -> Dict[str, Any]:
        """Get execution statistics"""
        total = len(self.execution_history)
        successful = sum(1 for h in self.execution_history if h['success'])
        
        avg_time = 0
        if total > 0:
            avg_time = sum(h['execution_time_ms'] for h in self.execution_history) / total
        
        return {
            'total_executions': total,
            'successful': successful,
            'failed': total - successful,
            'success_rate': successful / total if total > 0 else 0,
            'avg_execution_time_ms': avg_time
        }


# Common action handlers that can be reused

async def show_information(content: str, **kwargs) -> Dict[str, Any]:
    """Display information to the user"""
    return {'displayed': True, 'content_length': len(content)}

async def navigate_to(location: str, **kwargs) -> Dict[str, Any]:
    """Navigate to a screen/location"""
    return {'navigated': True, 'location': location}

async def query_data(source: str, query: str, **kwargs) -> Dict[str, Any]:
    """Query a data source"""
    return {'results': [], 'source': source}

async def send_notification(message: str, channel: str = 'app', **kwargs) -> Dict[str, Any]:
    """Send a notification"""
    return {'sent': True, 'channel': channel}
