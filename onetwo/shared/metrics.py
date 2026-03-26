from prometheus_client import Counter

runtime_events_accepted_total = Counter(
    "onetwo_runtime_events_accepted_total",
    "Total number of events accepted on POST /runtime/events",
)
