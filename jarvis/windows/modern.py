"""Windows's newer functions answer later, and want a thread that is set up for them."""

import asyncio
from collections.abc import Coroutine
from concurrent.futures import ThreadPoolExecutor

SECONDS = 5


def ask_windows(question: Coroutine) -> object:
    def ask() -> object:
        from winrt.runtime import ApartmentType, init_apartment, uninit_apartment

        init_apartment(ApartmentType.MULTI_THREADED)
        try:
            return asyncio.run(asyncio.wait_for(question, SECONDS))
        finally:
            uninit_apartment()

    with ThreadPoolExecutor(1) as thread:
        return thread.submit(ask).result()
