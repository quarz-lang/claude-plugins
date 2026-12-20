# Frequent checker errors (Quarz 0.1.0)

Each entry gives the first line of the message as `quarz check` prints
it, the cause and the fix. Fix the first error first: later ones are
often its consequences. For example, an unknown name makes a variable
`Nil`, and every call on it then fails.

## Ruby habits

- **`parameter `a` needs a type annotation`**. Every parameter has a
  type: `def f(a: Int)`. A block's parameters take theirs from the
  method they are given to.
- **`undeclared field `@x``**. Declare the field in the class body
  (`@x: Int`), or take it as a parameter: `def initialize(@x: Int); end`.
- **`field `@x` is immutable`**. A field assigned after `initialize`
  needs `var`: `var @x: Int`.
- **`undefined method `<<` for Array[Int]; Array is immutable: ...`**, and the
  same for `[]=` on a `Hash`. Rebind: `xs = xs.push(v)`,
  `h = h.put(k, v)`, `h = h.update(k) { |old| (old || 0) + 1 }`. Or
  fill a builder: `Array.build { |b| ... }`, `Hash.build { |b| b[k] = v }`.
- **`undefined method `size` for Nil`**, on a value that may be `nil`
  (`first`, `last`, `max`, `min_by`, `find`, `[]?`, `gets?`). Narrow it first:
  `if x`, `x || default`, `return unless x`, `x&.size`. Then the value
  is the type without `nil`.
- **`argument `s` of area(s: Shape) -> Float expects Shape but found
  Shape?`**, or **`cannot assign Int? to `a` of type Int`**. The value
  may be `nil`, as `xs.last` is. Narrow it first, as above.
- **`cannot assign Nil to `x` of type String`**, or **`method `f` returns
  Int but its body has type Nil`**. Write the type with `?`: `x: String?`,
  `-> Int?`. A path that falls off the end of an `if` without `else`
  gives `nil`.
- **``A#to_s` replaces `Object#to_s`, which has a body: write `override
  def` ...``**. Write `override def to_s -> String`. The same holds for
  an exception's `message` and any inherited method with a body.
- **``String` is already defined; classes cannot be reopened (use
  `extension`)``**. Add methods from outside a class with an
  extension in a module, and `using` the module:

  ```crystal
  module Shout
    extension String
      def shout -> String = upcase + "!"
    end
  end

  using Shout
  puts "hi".shout
  ```
- **`Quarz has no `and`: write `&&` ...`**. The same holds for `or`
  and `not`.
- **`argument `other` of +(other: String) -> String expects String but
  found Int`**. No implicit conversion: interpolate (`"#{n}"`) or call
  `to_s`.
- **`` `case` does not cover: Shape; a NoMatchingPatternError is raised
  at run time``** (a warning). An abstract class may have other
  subclasses, so a `case` over its subclasses is never complete. Add an
  `else`, or make the type an `enum`, whose `case/in` the checker sees
  as complete.

## Crystal syntax, which Quarz does not have

Quarz's types look like Crystal's, but its syntax is Ruby's. These
give errors that do not name the fix:

| Written | Error | Quarz |
|---|---|---|
| `[] of Int`, `{} of String => Int` | `expected end of line, found identifier `of`` | `xs: Array[Int] = []`, `h: Hash[String, Int] = {}` |
| `Hash(String, Int).new`, `Array(Int)` | `undefined method `Hash` for main` | `Hash[String, Int]`, `Array[Int]`: type arguments in `[]` |
| `getter x : Int`, `property x : Int` | `expected end of line, found `:`` | `@x: Int` and `attr_reader :x`, or `var @x: Int` and `attr_accessor :x` |
| `rescue e : MyError` | `expected a type, found identifier `e`` | `rescue MyError => e` |
| `sealed abstract class` | `expected end of line, found `class`` | An `enum` |
| `x : Int = 1`, `@x : Int` (a space before the colon) | `expected end of line, found `:`` | `x: Int = 1`, `@x: Int` |
| `def f(x: Int) : Int`, `def f : Int` | `expected an expression, found `:`` | `def f(x: Int) -> Int` |

## Concurrency

- A value captured by a task's block, or sent on a channel, must be
  Shareable. A class needs `include Shareable` (with no `var` fields)
  to be. A builder never is. See `concurrency.md`.
- A task's block cannot assign an outer variable. Return the value, and
  `await` it.
- An empty collection or channel whose element type nothing decides
  needs it written: `Channel[Int].new`, `xs: Array[Int] = []`.

## JSON

- A JSON `null` is a `JSON::Value` (`null?` is true), not Quarz's
  `nil`, so `v.nil?` is false. Read it with the `?` accessors, which
  give `nil` for another kind: `v["email"].as_s? || "none"`.
- To read a whole document into types, `JSON.decode[Array[User]](text)`
  with `data User = (name: String, email: String?)` maps `null` to
  `nil`.
