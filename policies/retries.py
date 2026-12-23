"""Provider and operation retry policy extension seam.

A run retries a model call that fails with a rate limit, an overload, or another
retryable provider error. The default RetryPolicy() gives up after 5 attempts;
rate limits and overloads are spread over up to 300 seconds, other failures
over 7.5 to 9.5 seconds of backoff. To wait out longer outages or usage
limits, define a RetryPolicy here and pass it to
CayuConfig(run=RunDefaults(retry_policy=...)) in configuration/runtime.py for
every run, or to RunRequest(retry_policy=...) for one run. See
`uv run --no-sync cayu guide providers#provider-retries`.
"""
