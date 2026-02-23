import asyncio

async def fetch_all(urls):
    tasks = [fetch(url) for url in urls]
    results = await asyncio.gather(*tasks)  # One failure cancels all, no return_exceptions
    return results

async def fetch(url):
    raise ConnectionError(f"Failed to fetch {url}")

async def fire_and_forget(coro):
    asyncio.create_task(coro)  # Unhandled task exception

async def process_stream(stream):
    async for item in stream:
        process_item(item)  # If this raises, stream is abandoned without cleanup

def process_item(item):
    if not item:
        raise ValueError("Empty item")

async def timeout_without_cleanup(resource):
    try:
        await asyncio.wait_for(resource.process(), timeout=5.0)
    except asyncio.TimeoutError:
        pass  # Resource not cleaned up after timeout
