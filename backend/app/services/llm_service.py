# 与大模型对话的服务
from random import choice
from openai import OpenAI
from app.config import settings


def complete_text(system_prompt: str, user_prompt: str) -> str:
    """接收系统生成SQL的规则与当前用户的问题，调用大模型并返回完整的输出文本，失败的时候直接抛异常"""

    # 检查连接设置
    if not all((settings.LLM_BASE_URL, settings.LLM_API_KEY, settings.LLM_MODEL)):
        raise ValueError("请完成大模型相关的配置")
    # 这里抛出ValueError而不是BusinessException是因为ValueError是要给大模型看的，BusinessException是给前端看的

    # 检查时间配置
    if settings.LLM_TIMEOUT_SECONDS <= 0:
        raise ValueError("大模型的超时时间配置必须大于0")

    # with....as....  语句管理，自动关闭
    with OpenAI(
        base_url=settings.LLM_BASE_URL,
        api_key=settings.LLM_API_KEY,
        timeout=settings.LLM_TIMEOUT_SECONDS,
        max_retries=0,  # 失败直接反馈，便于定位问题   也就是不执行重新连接了
    ) as client:
        response = client.chat.completions.create(
            model=settings.LLM_MODEL,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            stream=False,  # 禁止流式输出
        )
        # 先考虑边界，错误，在考虑正常情况
        if not response.choices:
            raise ValueError("模型没有返回结果")
        choice = response.choices[0]
        if choice.finish_reason != "stop":
            raise ValueError("模型未正常返回文本生成")
        content = choice.message.content
        if not isinstance(content, str) or not content.strip():
            raise ValueError("模型没有返回有效的文本")

        # 正常情况
        return content.strip()
