---
name: write-quarz
description: Write or change Quarz code (.qz files) — a statically typed language that looks like Ruby but refuses many Ruby habits. Load before writing or editing any .qz file, before fixing a `quarz check` error, and when asked to write a program, a library or tests in Quarz.
---

# Writing Quarz

Written for **Quarz 0.1.0**. Run `quarz --version`. If it prints another
version, these notes may be out of date: trust the checker and
`quarz doc`.

Quarz reads like Ruby, but it is statically typed, its built-in
collections and strings are immutable, and nothing is reopened at run
time. Most first errors come from writing Ruby. Read the table below
before writing; the files in `reference/` have the details.

## The loop

1. Write the file.
2. Run `quarz check FILE`. It type-checks without running, and prints
   nothing when the file passes. Fix every error it reports: the
   messages usually name the fix.
3. Run `quarz run FILE [ARGS]`.

Look up an API before guessing it. `quarz doc NAME` prints the
standard library's documentation (`quarz doc Array`,
`quarz doc Hash#update`, `quarz doc JSON`). The same reference is at
https://api.quarz.dev.

## The Ruby habits the checker refuses

| Ruby | Quarz |
|---|---|
| `def f(a, b = 1, k:)` | `def f(a: Int, b: Int = 1, *, k: Bool) -> String`. Every parameter has a type. Keyword-only parameters come after `*`. No `-> T` means the method returns nothing (`Void`) |
| `@x = 1` in `initialize` creates the field | Declare fields in the class body: `@x: Int`, or `var @x: Int` when it is reassigned. `def initialize(@x: Int); end` assigns a field from a parameter |
| `arr << x`, `h[k] = v`, `h[k] += 1`, `str << "a"` | `Array`, `Hash`, `Set` and `String` are immutable. Rebind: `arr = arr.push(x)`, `h = h.put(k, v)`, `h = h.update(k) { \|v\| (v \|\| 0) + 1 }` |
| (the same) | A `!` method on an immutable value rebinds the variable: `arr.push!(x)` is `arr = arr.push(x)`, `h.put!(k, v)`, `arr.sort!` |
| (the same, in a loop) | Fill a builder: `Array.build { \|b\| b << x }`, `String.build`, `Hash.build` |
| `x = nil` in a `String` variable | `nil` fits only a type written `T?` (`String?`). Narrow it before use: `if x`, `x \|\| default`, `return unless x`, `x&.size` |
| `arr[i]`, `h[k]` give `nil` when missing | They raise. Use `arr[i]?` and `h[k]?` for `T?`, or `h.fetch(k, default)` |
| `arr.first`, `last`, `max`, `min_by`, `find` used as an element | They return `T?`, because the array may be empty. Narrow first: `if (x = xs.last) ... end`, or `xs.last \|\| default` |
| `Struct.new(:x, :y)`, `Data.define` | `data Point = (x: Int, y: Int)`: immutable, with `==` and `inspect` |
| A class hierarchy as a sum type | `enum Shape` with `variant Circle(r: Float)` lines. `case s in Shape::Circle(r:) then ...` must cover every variant |
| Reopening a class (`class String; def shout; end; end`) | Not allowed. Write `extension String ... end` inside a module, and `using` that module where it is needed |
| Duck typing | A `module` with `abstract def` is an interface. `include` it, or add conformance from outside with `extension T; include M; end` |
| `$global`, `@@class_var` | Constants, whose values must be Shareable. Use an `Atom` in a constant for shared state that changes |
| `def to_s`, `def message` replacing an inherited method | `override def to_s -> String`. Replacing a method that has a body without `override` is an error |
| `Thread`, `Mutex`, `Queue` | `Task.scope` with `scope.spawn`, `Channel`, `Atom`. See `reference/concurrency.md` |
| `send`, `define_method`, `method_missing`, `respond_to?`, `eval` | None. Test the type (`is_a?`, `case/in`), or use a module |
| `rows.each { \|a, b\| }` over arrays of arrays | An error. Take one parameter and match it: `\|row\| row => [a, b]`. Pairs from a `Hash` or `zip` do spread |
| `expr rescue fallback`, `and`/`or`/`not` | Syntax errors. Write `begin/rescue K ... end`, and `&&`, `\|\|`, `!` |
| `2 ** 70` | `Int` is 64-bit and raises `OverflowError`. Use `Integer` for big numbers (`2.to_integer ** 70`), and `Decimal` (`require "decimal"`) for money |
| `for x in xs` as a loop | `for` is a comprehension that returns an array. Loop with `each` |
| A bare `super` passing the arguments | A bare `super` passes nothing. Write `super(...)` to pass the method's arguments |
| Statements in a class body | A class body holds declarations only |

**Quarz is not Crystal.** Its types look like Crystal's, but its syntax
is Ruby's. Their errors do not name the fix:

- `[] of Int` → `xs: Array[Int] = []`.
- `Hash(String, Int)` → `Hash[String, Int]`.
- `getter x : Int` → `@x: Int` plus `attr_reader :x`.
- `rescue e : E` → `rescue E => e`.
- `x : Int` → `x: Int`, with no space before the colon.
- `def f : Int` → `def f -> Int`.
- No `sealed`: use an `enum`.

## Shapes to start from

```crystal
class Account
  @owner: String
  var @balance: Int
  var @history: Array[String] = []

  def initialize(@owner: String, @balance: Int = 0); end

  def deposit(amount: Int)
    raise ArgumentError, "amount must be positive" if amount <= 0
    @balance += amount
    @history = @history.push("deposit #{amount}")
  end

  def balance -> Int = @balance
end

class InsufficientFunds < StandardError; end

data Point = (x: Int, y: Int)

enum Shape
  variant Circle(r: Float)
  variant Rect(w: Float, h: Float)
end

def area(s: Shape) -> Float
  case s
  in Shape::Circle(r:) then 3.14159 * r * r
  in Shape::Rect(w:, h:) then w * h
  end
end

def find(names: Array[String], prefix: String) -> String?
  names.find { |n| n.start_with?(prefix) }
end

counts: Hash[String, Int] = {}
%w[a b a].each { |w| counts = counts.update(w) { |c| (c || 0) + 1 } }

if (n = find(["x", "yy"], "y"))
  puts n.upcase              # n is a String here
end
name = find([], "z") || "none"
```

- An empty literal takes its type from its later uses in the method.
  When nothing decides it (a task captures it, it is sent on a
  channel), write it: `xs: Array[Int] = []`.
- A top-level `def` is a function: it has no `self`, and it cannot see
  the script's local variables. Pass them as arguments.
- A JSON `null` is a `JSON::Value` whose `null?` is true, not `nil`.
  Read it with `as_s?` and the like.
- `p`, `puts`, string interpolation, blocks, `yield`, `&:sym`,
  `case/when`, `case/in`, ranges, heredocs and `begin/rescue/ensure`
  work as in Ruby.

## Concurrency in short

```crystal
total = Task.scope do |scope|
  tasks = (0...4).map { |i| scope.spawn { (i * 10 + 1..(i + 1) * 10).sum } }
  tasks.map(&:await).sum
end
```

- A task's block captures by value, and what it captures must be
  Shareable: numbers, strings, immutable collections, `data` types,
  `Channel`, `Atom`. Builders, and classes that do not
  `include Shareable`, are not Shareable.
- A task cannot assign an outer variable. Return a value, which
  `await` gives back, or send it on a `Channel[T]`, or update an `Atom`.
- `reference/concurrency.md` has channels, `Atom` and the errors.

## Where to read more

- `reference/errors.md`: frequent checker errors and their fixes.
- `reference/concurrency.md`: tasks, scopes, channels, `Atom`,
  Shareable.
- `reference/stdlib.md`: which library to `require` for JSON, time,
  decimals, HTTP, command-line options and tests, and how to find a
  method.
- The language documents, at the version these notes were written for:
  https://github.com/quarz-lang/quarz/tree/v0.1.0/docs, and
  `docs/07-ruby-diff.md` there for the full list of Ruby differences.
