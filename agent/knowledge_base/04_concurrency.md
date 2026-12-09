# Concurrent execution and thread safety in Python

## Threads in the dashboard
Two kinds of threads touch the same data: the paho-mqtt network thread (writes readings)
and Flask request threads (read readings). Without synchronisation a reader could see a
half-updated structure, and counters such as `count += 1` can lose increments because
the operation is read-modify-write and not atomic.

## threading.Lock
    import threading
    lock = threading.Lock()
    with lock:
        data[topic] = new_value
        counter += 1
`with lock:` acquires the lock and always releases it, even on exceptions. Keep critical
sections short; never do network I/O while holding a lock.

## Return copies
A getter must return a copy (`copy.deepcopy`) made while the lock is held. Returning the
internal dict would let the caller read it while another thread changes it.

## The GIL
The Global Interpreter Lock means one thread runs Python bytecode at a time, but threads
can still switch between bytecodes, so compound operations are not atomic. Locks are
still required.

## Testing thread safety
Start several threads that update the store many times, join them, and assert that the
final counter equals threads × iterations.

## Dependency injection for time
Pass `clock=time.time` into classes; tests pass a fake clock to control timestamps and
test "stale data" logic deterministically.
