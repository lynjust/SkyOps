import asyncio
import json
from app.agents.orchestrator import orchestrator
from app.domain.models import AgentChatRequest

async def main():
    response = await orchestrator.handle_chat(AgentChatRequest(user_id='test_user', message='无人机怎么操作', context={}))
    print(json.dumps({
        'message': response.message,
        'route': response.structured_result['route'],
        'final_nlg': response.structured_result['debug']['final_nlg'],
        'answer': response.structured_result.get('answer'),
    }, ensure_ascii=False, indent=2))

asyncio.run(main())
