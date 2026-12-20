# Concurrency (Quarz 0.1.0)

Quarz has no threads, mutexes or shared mutable objects. Work runs in
**tasks**, which share only immutable or synchronized values. The full
text is `docs/04-concurrency.md` at
https://github.com/quarz-lang/quarz/tree/v0.1.0/docs.

## Tasks and scopes

```crystal
results = Task.scope do |scope|
  tasks = chunks.map { |c| scope.spawn { c.sum } }   # Array[Task[Int]]
  tasks.map(&:await)
end
```

- `Task.scope` waits for every task spawned in it before it returns. It
  returns the block's value.
- When a task fails, the scope cancels the others and raises the
  failure.
- `t.await` gives a task's value. If the task raised, `await` raises
  the same exception.
- `Task.spawn { }` outside a scope works too. When the main code ends,
  the program ends, and any task still running is cancelled. Prefer a
  scope.
- Tasks switch only where they wait: a channel, `await`, `Task.sleep`,
  IO, `Task.yield`. A loop that computes keeps its worker until it ends.

## What a task's block may capture

The block captures **by value**, and every captured value must be
**Shareable**.

- Shareable: `nil`, booleans, numbers, `Symbol`, `String`, `Bytes`,
  ranges, `Array`/`Hash`/`Set` of Shareable values, `data` and `enum`
  types whose fields are Shareable, classes that `include Shareable`,
  `Channel`, `Atom`, `Task`, exceptions.
- Not Shareable: builders (`Array::Builder` ...), `Enumerator`, and
  classes that do not `include Shareable`.
- A class may `include Shareable` only if it has no `var` fields and
  all its fields are Shareable.
- A block may not assign an outer local. Return the value instead, or
  send it on a channel, or update an `Atom`.
- An empty literal a task's block captures needs its type written
  (`xs: Array[Int] = []`). A channel needs its element type where it
  is made, as a later `send` does not decide it: `Channel[Int].new`,
  not `Channel.new`.

## Channels

```crystal
ch = Channel[Int].new(capacity: 8)    # capacity 0 (the default): send waits for receive
Task.scope do |scope|
  4.times { |i| scope.spawn { ch.send(i * i) } }
end
ch.close
p ch.to_a.sum                         # a channel is Enumerable; each/to_a read until closed
```

- `receive` waits. It raises `Channel::Closed` once the channel is
  closed and empty. `receive?` gives `nil` instead.
- `ch.each { |v| ... }` receives until the channel is closed. Close it
  when the senders are done, or the reader waits forever.
- When every task waits and none can go on, the runtime stops the
  program with `DeadlockError`, listing the blocked tasks.
- `Channel.select` waits on several channels.

## Atom

```crystal
counter = Atom.new(0)
Task.scope do |scope|
  10.times { scope.spawn { counter.update { |n| n + 1 } } }
end
p counter.value                       # 10
```

- `update` may run its block more than once, so keep the block free of
  side effects.
- An `Atom` in a constant replaces Ruby's global and class variables:
  `STATS = Atom.new({requests: 0})`.

## Blocking work

`Task.blocking { }` runs blocking code (a C call, heavy file work) on a
helper thread, so other tasks keep running.
