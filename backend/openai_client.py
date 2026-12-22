import os

from openai import APIError, APITimeoutError, AsyncOpenAI, Omit, omit
from openai.types.responses import ResponseTextConfigParam

DEFAULT_MODEL = "gpt-6.1-terra"
REQUEST_TIMEOUT_SECONDS = 15.0
CHECK_QUESTION = "What is 2 + 2? Answer with only the number."


class MissingOpenAIAPIKeyError(RuntimeError):
    pass


class OpenAITimeoutError(RuntimeError):
    pass


class OpenAIRequestError(RuntimeError):
    pass


async def create_openai_response(
    input: str,
    *,
    instructions: str | Omit = omit,
    text: ResponseTextConfigParam | Omit = omit,
) -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise MissingOpenAIAPIKeyError(
            "The AI assistant is not set up. Add OPENAI_API_KEY to .env and "
            "restart the app."
        )

    model = os.getenv("OPENAI_MODEL", DEFAULT_MODEL)
    client = AsyncOpenAI(
        api_key=api_key,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=0,
    )
    try:
        response = await client.responses.create(
            model=model,
            input=input,
            instructions=instructions,
            text=text,
        )
    except APITimeoutError as error:
        raise OpenAITimeoutError(
            "The AI assistant took too long to respond. Please try again."
        ) from error
    except APIError as error:
        raise OpenAIRequestError(
            "The AI service could not complete the request. Please try again later."
        ) from error
    finally:
        await client.close()

    return response.output_text.strip()


async def check_openai() -> str:
    return await create_openai_response(input=CHECK_QUESTION)
