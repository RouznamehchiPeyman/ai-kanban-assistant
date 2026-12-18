import os

from openai import APIError, APITimeoutError, AsyncOpenAI

DEFAULT_MODEL = "gpt-6.1-terra"
REQUEST_TIMEOUT_SECONDS = 15.0
CHECK_QUESTION = "What is 2 + 2? Answer with only the number."


class MissingOpenAIAPIKeyError(RuntimeError):
    pass


class OpenAITimeoutError(RuntimeError):
    pass


class OpenAIRequestError(RuntimeError):
    pass


async def check_openai() -> str:
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise MissingOpenAIAPIKeyError("OPENAI_API_KEY is not set.")

    model = os.getenv("OPENAI_MODEL", DEFAULT_MODEL)
    client = AsyncOpenAI(
        api_key=api_key,
        timeout=REQUEST_TIMEOUT_SECONDS,
        max_retries=0,
    )
    try:
        response = await client.responses.create(
            model=model,
            input=CHECK_QUESTION,
        )
    except APITimeoutError as error:
        raise OpenAITimeoutError("The OpenAI request timed out.") from error
    except APIError as error:
        raise OpenAIRequestError("The OpenAI API request failed.") from error
    finally:
        await client.close()

    return response.output_text.strip()
