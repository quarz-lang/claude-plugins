# The standard library (Quarz 0.1.0)

## Finding a method

- `quarz doc Array`, `quarz doc Hash#update` and `quarz doc JSON` print
  the documentation of a class, a method or a module.
- The same reference is at https://api.quarz.dev.
- The collections have most of Ruby's `Enumerable` methods: `map`,
  `select`, `reject`, `reduce`, `sum`, `sort_by`, `group_by`, `tally`,
  `each_with_index`, `each_slice`, `min_by`, `zip`. They return new
  values.
- `[]` raises when nothing is there, and `[]?` gives `nil`; `gets`
  raises at the end of input, and `gets?` gives `nil`. Methods that
  pick one element (`first`, `last`, `max`, `min`, `max_by`, `min_by`,
  `find`) return `T?` without a `?` in their names, because the
  collection may be empty.
- To grow a collection, rebind it: `arr = arr.push(x)`,
  `h = h.put(k, v)`, `h = h.update(k) { |old| ... }` (`old` is `nil`
  when the key is new), `s = s.add(x)`. In a loop, build it instead:
  `Array.build`, `Hash.build`, `String.build`, `Set.build`.

## Built in, no `require`

`Int`, `Integer` (big), `Float`, `String`, `Symbol`, `Bytes`, `Array`,
`Hash`, `Set`, `Range`, `Regexp`, `Time`, `Duration`, `File`, `Dir`,
`IO`, `STDIN`/`STDOUT`/`STDERR`, `ENV`, `ARGV`, `Process`, `Random`,
`Math`, `Task`, `Channel`, `Atom`.

## Libraries

Each one loads when the program names it. `require "json"` and the like
also work.

| Library | What it has |
|---|---|
| `json` | `JSON.parse(text)` gives a `JSON::Value` (`as_s`, `as_i`, `as_a`, `as_h`, `[]`, `null?`). `JSON.decode[T](text)` decodes into a type you write, such as a `data` type. `JSON.generate(value)` and `pretty_generate` |
| `decimal` | `Decimal`: exact base-ten numbers, for money. `Decimal.parse("19.99")`, `Decimal.new(1999, scale: 2)` |
| `time` | `Time` and `Duration` are built in; `require "time"` is accepted |
| `uri` | `URI.parse`, percent-encoding, form encoding |
| `http` | An HTTP/1.1 server, and `HTTP::Client` with `HTTP.get` and the like |
| `command_line` | `CommandLine`: a command's options and arguments, declared in a class |
| `logger` | `Logger` with levels, in text or JSON |
| `digest`, `crypto`, `base64` | SHA-256, MD5, HMAC; RSA, AES-GCM, argon2id; Base64 |
| `socket`, `tls` | TCP sockets and TLS |
| `test` | `Test::Case` with `assert_equal` and the like, run by `quarz test` |

## Tests

```crystal
# test/stack_test.qz
require "test"

class StackTest < Test::Case
  @items: Array[Int] = [1, 2]       # a field with a value is a fixture, made for each test

  def test_last
    assert_equal(2, @items.last)
  end
end
```

`quarz test test/` runs the `*_test.qz` files there; in a cog, `quarz test` alone
runs its `test/`.

## Cogs (packages)

A cog is a git repository with a `Cog.toml`, pinned in `Cog.lock`. Its
module is visible without a `require`. `quarz --help` lists the `quarz
cog` commands. See `docs/10-cogs.md` at
https://github.com/quarz-lang/quarz/tree/v0.1.0/docs.
