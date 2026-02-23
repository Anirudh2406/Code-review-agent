import asyncio

async def fetch_all_wrong(urls):
    results = []
    for url in urls:
        result = await fetch(url)  # Sequential, not concurrent
        results.append(result)
    return results

async def fetch(url):
    await asyncio.sleep(0.1)
    return f"data from {url}"

shared_state = {}

async def update_state(key, value):
    current = shared_state.get(key, 0)
    await asyncio.sleep(0)  # Yields control, allowing interleaving
    shared_state[key] = current + value  # Lost update

async def timeout_leak():
    task = asyncio.create_task(long_running())
    try:
        await asyncio.wait_for(asyncio.shield(task), timeout=1.0)
    except asyncio.TimeoutError:
        pass  # task still running, never cancelled

async def long_running():
    await asyncio.sleep(100)

def blocking_in_async():
    import time
    time.sleep(5)  # Blocks the event loop
