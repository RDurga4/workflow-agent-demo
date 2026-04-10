import os

from langchain_openai import AzureChatOpenAI


def get_llm() -> AzureChatOpenAI:
    """
    Creates an Azure OpenAI chat model client using these env vars:
    - AZURE_OPENAI_DEPLOYMENT_NAME
    - AZURE_OPENAI_API_KEY
    - AZURE_OPENAI_API_VERSION
    - AZURE_OPENAI_ENDPOINT
    """
    deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT_NAME")
    api_key = os.getenv("AZURE_OPENAI_API_KEY")
    api_version = os.getenv("AZURE_OPENAI_API_VERSION")
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT")

    missing = [k for k, v in {
        "AZURE_OPENAI_DEPLOYMENT_NAME": deployment,
        "AZURE_OPENAI_API_KEY": api_key,
        "AZURE_OPENAI_API_VERSION": api_version,
        "AZURE_OPENAI_ENDPOINT": endpoint,
    }.items() if not v]

    if missing:
        raise RuntimeError(f"Missing required Azure OpenAI environment variables: {', '.join(missing)}")

    # temperature=0 for deterministic extraction/structuring
    return AzureChatOpenAI(
        azure_deployment=deployment,
        api_key=api_key,
        api_version=api_version,
        azure_endpoint=endpoint,
        temperature=0,
    )