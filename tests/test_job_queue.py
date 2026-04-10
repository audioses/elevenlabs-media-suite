import time

from workers.job_queue import JobQueue, Job

def test_submit_callable():
    q = JobQueue(max_workers=1)

    def work():
        return 42

    job = q.submit(work)
    # job should have an id and a future we can wait on
    assert hasattr(job, "id") and job.id
    job._future.result(timeout=2)
    assert job.status == "done"
    assert job.result == 42

    q.shutdown()

def test_submit_job_instance():
    q = JobQueue(max_workers=1)

    def work2(x, y=0):
        return x + y

    j = Job(func=work2, args=(2,), kwargs={"y": 3})
    submitted = q.submit(j)
    assert submitted is j
    submitted._future.result(timeout=2)
    assert submitted.status == "done"
    assert submitted.result == 5

    q.shutdown()