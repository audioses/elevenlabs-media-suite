import threading
import uuid
import concurrent.futures
import typing
import queue
import time

class Job:
    def __init__(self, func: typing.Callable, args: typing.Tuple = (), kwargs: typing.Dict = None, description: str = ""):
        """
        Represents a unit of work executed in the JobQueue.

        func: callable to execute
        args, kwargs: passed to func when executed
        description: human-readable description
        """
        self.id = str(uuid.uuid4())
        self.func = func
        self.args = args or ()
        self.kwargs = kwargs or {}
        self.description = description
        self.result = None
        self.error = None
        self.status = "pending"  # pending, running, done, failed
        self.started_at = None
        self.finished_at = None
        self._future: typing.Optional[concurrent.futures.Future] = None

class JobQueue:
    def __init__(self, max_workers: int = 4):
        self.executor = concurrent.futures.ThreadPoolExecutor(max_workers=max_workers)
        self.jobs: typing.Dict[str, Job] = {}
        self._lock = threading.Lock()

    def submit(
        self,
        job: typing.Union[Job, typing.Callable],
        callback: typing.Optional[typing.Callable[[Job], None]] = None,
        *,
        args: typing.Tuple = (),
        kwargs: typing.Dict = None,
        description: str = "",
    ) -> Job:
        """
        Submit either a Job instance or a callable.

        If a callable is provided, it will be wrapped into a Job.
        Optional args/kwargs/description params are used when wrapping a callable.
        """
        # If caller passed a plain callable, wrap it in a Job
        if isinstance(job, Job):
            j = job
        elif callable(job):
            j = Job(func=job, args=args or (), kwargs=kwargs or {}, description=description or "")
        else:
            raise TypeError("submit() expects a Job instance or a callable")

        with self._lock:
            self.jobs[j.id] = j

        def _run():
            j.status = "running"
            j.started_at = time.time()
            try:
                j.result = j.func(*j.args, **j.kwargs)
                j.status = "done"
            except Exception as e:
                j.error = e
                j.status = "failed"
            finally:
                j.finished_at = time.time()
                if callback:
                    try:
                        callback(j)
                    except Exception:
                        pass
            return j

        future = self.executor.submit(_run)
        j._future = future
        return j

    def get_job(self, job_id: str) -> typing.Optional[Job]:
        return self.jobs.get(job_id)

    def list_jobs(self) -> typing.List[Job]:
        return list(self.jobs.values())

    def shutdown(self, wait: bool = True):
        self.executor.shutdown(wait=wait)