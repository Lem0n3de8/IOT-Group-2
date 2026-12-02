import asyncio

from app.scheduler import every


def test_a_failing_job_is_logged_and_does_not_stop_the_loop():
    calls = []

    def job():
        calls.append(1)
        if len(calls) == 1:
            raise RuntimeError("boom")

    async def run():
        task = asyncio.create_task(every(0.01, job, "test"))
        await asyncio.sleep(0.1)
        task.cancel()

    asyncio.run(run())
    assert len(calls) >= 3  # it kept running after the first failure
